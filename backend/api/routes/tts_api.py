import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.api_keys import PersonalKeyRequiredError
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.error_diagnostics import diagnose_provider_error
from backend.core.global_settings import read_server_settings
from backend.core.tts_preferences import TTS_SLOTS_KEY
from backend.engine.audio.browser_tts import NO_SERVER_AUDIO_DETAIL, is_browser_provider
from backend.engine.audio.openai_compatible_tts import (
    OPENAI_COMPATIBLE_PROVIDER,
    SpeechEndpoint,
    SpeechServerAuthError,
    normalize_response_format,
    resolve_speech_api_key,
)
from backend.engine.audio.speaker_voice import (
    NarratorVoices,
    SpeakerVoices,
    elevenlabs_speaker_voice,
    resolve_speaker_voices,
)
from backend.engine.audio.tts_engine import (
    TTSEngine,
    TTSModelSwitchSuggestionError,
    TTSProviderError,
    TTSRateLimitError,
    TTSTimeoutError,
)
from backend.engine.audio.tts_slots import (
    NARRATION_SLOT,
    clean_slot_overrides,
    merge_slot_override,
    slot_name,
    slot_profile,
)
from backend.engine.audio.voice_casting import provider_api_key
from backend.engine.audio.voice_provider_map import effective_voice_map
from backend.models.game_session import GameSession
from backend.models.server_settings import ServerSettings
from backend.models.session_state import SessionState
from backend.models.user import User

router = APIRouter(prefix="/tts", tags=["TTS"])
logger = logging.getLogger(__name__)
DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"
DEFAULT_ELEVENLABS_MODEL = "eleven_v4"
SUPPORTED_TTS_MODELS = {
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
}

TTS_MODEL_ALIASES = {
    # Legacy aliases for backward compatibility
    "gemini-2.5-flash-preview-tts": "gemini-3.8-flash-tts",
    "gemini-2.5-flash-tts-preview": "gemini-3.8-flash-tts",
    "gemini-2.5-flash-tts": "gemini-3.8-flash-tts",
    "gemini-3.1-flash-tts-preview": "gemini-3.8-flash-tts",
}

_TRUTHY_STRINGS = ("true", "1", "yes", "on")


@dataclass(frozen=True)
class ResolvedTTSConfig:
    provider: str
    api_key: Optional[str]
    voice: str
    elevenlabs_voice_id: str
    use_vocal_tags: bool
    use_streaming: bool
    model: str
    speech_endpoint: Optional[SpeechEndpoint] = None
    # Voice-list id -> {provider: voice} (see engine/audio/voice_provider_map.py).
    voice_map: dict[str, dict[str, str]] = field(default_factory=dict)


def _coerce_bool(value: Any, default: bool) -> bool:
    """Coerce DB-stored flags (bool, 0/1, "true"/"false") to a real boolean."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).lower() in _TRUTHY_STRINGS


def _resolve_model(provider: str, raw_model: Any) -> str:
    if provider == OPENAI_COMPATIBLE_PROVIDER:
        return str(raw_model or "").strip()
    default = DEFAULT_ELEVENLABS_MODEL if provider == "elevenlabs" else DEFAULT_TTS_MODEL
    model = str(raw_model or default).strip()
    model = TTS_MODEL_ALIASES.get(model, model)
    if provider == "google" and model not in SUPPORTED_TTS_MODELS:
        logger.warning(
            "Unsupported Google TTS model '%s' configured; falling back to %s.",
            model,
            DEFAULT_TTS_MODEL,
        )
        return DEFAULT_TTS_MODEL
    return model


def _resolve_api_key(provider: str, user: User) -> str:
    try:
        api_key = provider_api_key(provider, user)
    except PersonalKeyRequiredError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    if not api_key:
        raise HTTPException(
            status_code=400, detail=f"{provider.capitalize()} API Key not configured for TTS."
        )
    return api_key


def _speech_endpoint(tts_settings: dict, model: str, user: User) -> SpeechEndpoint:
    """Server, model, voice and (optional) key for the OpenAI-compatible provider."""
    base_url = str(tts_settings.get("custom_openai_url") or "").strip()
    try:
        api_key = resolve_speech_api_key(user.encrypted_api_keys, base_url)
    except PersonalKeyRequiredError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    return SpeechEndpoint(
        base_url=base_url,
        model=model,
        voice=str(tts_settings.get("custom_openai_voice") or "").strip(),
        api_key=api_key,
        response_format=normalize_response_format(tts_settings.get("custom_openai_format")),
        instructions=str(tts_settings.get("custom_openai_instructions") or "").strip(),
    )


async def _resolve_tts_settings_source(db: AsyncSession) -> ServerSettings:
    """TTS configuration and keys are server-wide."""
    return await read_server_settings(db)


async def _session_slot_override(
    db: AsyncSession, user_id: str, session_id: Optional[str], slot: str
) -> dict[str, Any]:
    """The player's in-game speech setup of ``slot`` stored on the session (empty when none)."""
    if not session_id:
        return {}
    session = (
        (
            await db.execute(
                select(GameSession)
                .where(GameSession.id == session_id, GameSession.user_id == user_id)
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if session is None:
        return {}
    state = (
        (
            await db.execute(
                select(SessionState).where(SessionState.session_id == session.id).limit(1)
            )
        )
        .scalars()
        .first()
    )
    if state is None:
        return {}
    stored = (state.entity_states or {}).get(TTS_SLOTS_KEY)
    return clean_slot_overrides(stored).get(slot, {})


def _config_from_profile(
    profile: dict[str, Any], settings_user: ServerSettings, current_user: User
) -> ResolvedTTSConfig:
    """The speech request configuration of one slot profile plus the caller's key for it."""
    provider = str(profile.get("provider", "google")).lower()
    if is_browser_provider(provider):
        raise HTTPException(status_code=409, detail=NO_SERVER_AUDIO_DETAIL)
    model = _resolve_model(provider, profile.get("selected_model"))
    is_compatible = provider == OPENAI_COMPATIBLE_PROVIDER
    endpoint = _speech_endpoint(profile, model, current_user) if is_compatible else None
    return ResolvedTTSConfig(
        provider=provider,
        api_key=endpoint.api_key if endpoint else _resolve_api_key(provider, current_user),
        voice=profile.get("selected_voice", "Puck"),
        elevenlabs_voice_id=profile.get("elevenlabs_voice_id", ""),
        use_vocal_tags=_coerce_bool(profile.get("use_vocal_tags"), True),
        use_streaming=_coerce_bool(profile.get("use_streaming"), False),
        model=model,
        speech_endpoint=endpoint,
        voice_map=effective_voice_map(settings_user.voice_provider_map),
    )


async def _resolve_tts_config(
    db: AsyncSession,
    current_user: User,
    require_enabled: bool = False,
    slot: str = NARRATION_SLOT,
    session_id: Optional[str] = None,
) -> ResolvedTTSConfig:
    """Server-wide TTS setup of ``slot`` (plus the session's choice) and the caller's key."""
    settings_user = await _resolve_tts_settings_source(db)
    tts_settings = settings_user.tts_settings or {}
    if require_enabled and not _coerce_bool(tts_settings.get("enabled"), False):
        raise HTTPException(status_code=400, detail="TTS is globally disabled in settings.")
    chosen_slot = slot_name(slot)
    profile = slot_profile(tts_settings, chosen_slot)
    override = await _session_slot_override(db, current_user.id, session_id, chosen_slot)
    return _config_from_profile(merge_slot_override(profile, override), settings_user, current_user)


def _resolve_elevenlabs_voice(config: ResolvedTTSConfig, voice_override: Optional[str]) -> str:
    """The ElevenLabs voice: the character's list or custom voice id, else the narrator voice."""
    return elevenlabs_speaker_voice(config.provider, config.elevenlabs_voice_id, voice_override)


def _resolve_speaker_voices(
    config: ResolvedTTSConfig, voice_override: Optional[str]
) -> SpeakerVoices:
    """The character's voice for the active provider (voice mapping), else the narrator voice."""
    narrator = NarratorVoices(config.voice, config.elevenlabs_voice_id, config.speech_endpoint)
    return resolve_speaker_voices(config.provider, narrator, config.voice_map, voice_override)


async def _normalize_session_ids(
    db: AsyncSession,
    current_user: User,
    adventure_id: Optional[str],
    session_id: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    """Older clients sent the game/session id via adventure_id; map it back."""
    if session_id or not adventure_id:
        return adventure_id, session_id
    session_res = await db.execute(
        select(GameSession)
        .where(GameSession.id == adventure_id, GameSession.user_id == current_user.id)
        .limit(1)
    )
    session = session_res.scalars().first()
    if not session:
        return adventure_id, session_id
    return session.template_id or adventure_id, session.id


_URL_PATTERN = re.compile(r"https?://\S+")
# Long unbroken letter/digit runs look like keys, tokens or request ids.
_TOKEN_PATTERN = re.compile(r"\b[A-Za-z0-9_\-]{24,}\b")
_MAX_REASON_CHARS = 240


def _safe_provider_reason(exc: Exception) -> str:
    """The provider's error text for the user, without URLs or token-like strings.

    The full exception stays in the server log only.
    """
    reason = _TOKEN_PATTERN.sub("[redacted]", _URL_PATTERN.sub("[url]", str(exc))).strip()
    if len(reason) > _MAX_REASON_CHARS:
        reason = reason[: _MAX_REASON_CHARS - 1].rstrip() + "…"
    return reason or "unknown provider error"


def _rate_limit_http_exception(exc: TTSRateLimitError) -> HTTPException:
    retry_after = exc.retry_after_seconds
    if not retry_after:
        return HTTPException(
            status_code=429, detail="TTS rate limit reached. Please retry in a moment."
        )
    seconds = max(1, int(round(retry_after)))
    return HTTPException(
        status_code=429,
        detail=f"TTS rate limit reached. Retry in about {seconds}s.",
        headers={"Retry-After": str(seconds)},
    )


class TTSGeneratePayload(BaseModel):
    text: str = Field(default="")
    scene_description: Optional[str] = Field(default=None)
    adventure_id: Optional[str] = Field(default=None)
    session_id: Optional[str] = Field(default=None)
    title: Optional[str] = Field(default=None)
    scene_name: Optional[str] = Field(default=None)
    tone: Optional[str] = Field(default=None)
    voice_override: Optional[str] = Field(default=None)
    speaker_voices: Optional[dict[str, Optional[str]]] = Field(default=None)
    director_notes: Optional[str] = Field(default=None)
    style_description: Optional[str] = Field(default=None)
    language: Optional[str] = Field(default=None)
    # Speech slot: "narration" (Game Master) or "dialogue" (spoken character lines).
    slot: Optional[str] = Field(default=None)

    @staticmethod
    def _coerce_required_text(value: Any) -> str:
        if isinstance(value, str):
            return value
        if value is None:
            return ""
        if isinstance(value, (int, float, bool)):
            return str(value)
        return ""

    @staticmethod
    def _coerce_optional_text(value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str):
            return value
        if isinstance(value, (int, float, bool)):
            return str(value)
        return None

    @field_validator("text", mode="before")
    @classmethod
    def _validate_text(cls, value: Any) -> str:
        return cls._coerce_required_text(value)

    @field_validator(
        "scene_description",
        "adventure_id",
        "session_id",
        "title",
        "scene_name",
        "tone",
        "voice_override",
        "director_notes",
        "language",
        "slot",
        mode="before",
    )
    @classmethod
    def _validate_optional_text(cls, value: Any) -> Optional[str]:
        return cls._coerce_optional_text(value)

    @staticmethod
    def _coerce_optional_uuid(value: Any) -> Optional[str]:
        if value is None:
            return None
        candidate = str(value).strip()
        if not candidate:
            return None
        try:
            return str(uuid.UUID(candidate))
        except (ValueError, AttributeError, TypeError):
            # Keep backward compatibility for non-UUID template/route ids.
            return candidate

    @field_validator("adventure_id", "session_id", mode="before")
    @classmethod
    def _validate_optional_uuid(cls, value: Any) -> Optional[str]:
        return cls._coerce_optional_uuid(value)


@router.post("/generate")
async def generate_tts(
    payload: TTSGeneratePayload = Body(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Manually generate speech for a given text.
    """
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Text is required for TTS generation.")

    adventure_id, session_id = await _normalize_session_ids(
        db, current_user, payload.adventure_id, payload.session_id
    )
    slot = slot_name(payload.slot)
    config = await _resolve_tts_config(
        db, current_user, require_enabled=True, slot=slot, session_id=session_id
    )
    logger.info(
        "[API] TTS Request: slot=%s, provider=%s, model=%s, text_len=%d",
        slot,
        config.provider,
        config.model,
        len(payload.text),
    )

    speaker = _resolve_speaker_voices(config, payload.voice_override)
    try:
        audio_url = await TTSEngine.generate_speech(
            text=payload.text,
            provider=config.provider,
            voice=speaker.voice,
            elevenlabs_voice_id=speaker.elevenlabs_voice_id,
            use_vocal_tags=config.use_vocal_tags,
            api_key=config.api_key,
            adventure_id=adventure_id,
            session_id=session_id,
            model_name=config.model,
            language=payload.language,
            use_streaming=config.use_streaming,
            speech_endpoint=speaker.speech_endpoint,
        )
    except TTSTimeoutError as exc:
        # The message says what timed out (connection or audio) and what to try.
        raise HTTPException(status_code=504, detail=f"TTS generation timed out. {exc}") from exc
    except TTSModelSwitchSuggestionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TTSRateLimitError as exc:
        raise _rate_limit_http_exception(exc) from exc
    except TTSProviderError as exc:
        logger.warning("TTS generation failed (provider=%s): %s", config.provider, exc)
        raise HTTPException(
            status_code=502, detail=f"TTS Provider error: {_safe_provider_reason(exc)}"
        ) from exc

    if not audio_url:
        raise HTTPException(status_code=500, detail="Failed to generate speech.")

    return {"audio_url": audio_url}


@router.post("/test-connection")
async def test_tts_connection_v2(
    slot: str = NARRATION_SLOT,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generates a short test sentence to verify the saved TTS setup of one slot."""
    tts_settings = (await _resolve_tts_settings_source(db)).tts_settings or {}
    profile = slot_profile(tts_settings, slot)
    if is_browser_provider(profile.get("provider")):
        # No server audio: the client plays the sample with its own speech synthesis.
        return {"status": "success", "browser": True, "message": "Browser voice"}
    return await _server_tts_test(await _resolve_tts_config(db, current_user, slot=slot))


async def _server_tts_test(config: ResolvedTTSConfig) -> dict[str, Any]:
    """Creates the test sentence with the server provider and reports the outcome."""
    test_text = "Tale Weaver connection test successful!"
    if config.use_vocal_tags:
        test_text = f"[excited] {test_text}"

    try:
        audio_url = await TTSEngine.generate_speech(
            text=test_text,
            provider=config.provider,
            voice=config.voice,
            elevenlabs_voice_id=config.elevenlabs_voice_id,
            use_vocal_tags=config.use_vocal_tags,
            api_key=config.api_key,
            model_name=config.model,
            speech_endpoint=config.speech_endpoint,
        )
    except (
        TTSModelSwitchSuggestionError,
        TTSRateLimitError,
        TTSTimeoutError,
        TTSProviderError,
    ) as exc:
        return {"status": "error", "message": _test_failure_message(exc, config)}
    if not audio_url:
        return {"status": "error", "message": "Failed to generate test audio."}
    return {"status": "success", "audio_url": audio_url}


def _test_failure_message(exc: Exception, config: ResolvedTTSConfig) -> str:
    """What the admin reads when the connection test fails."""
    if isinstance(exc, TTSModelSwitchSuggestionError):
        return "The selected TTS model is currently unavailable. Please choose a different model and try again."
    if isinstance(exc, TTSRateLimitError):
        return "TTS rate limit reached. Please retry in a moment."
    if isinstance(exc, TTSTimeoutError):
        return f"TTS request timed out. {exc}"
    if isinstance(exc, SpeechServerAuthError):
        # Already names the server, the status and where the key goes.
        return str(exc)
    logger.warning(
        "TTS connection test failed (provider=%s, model=%s): %s",
        config.provider,
        config.model,
        exc,
    )
    return diagnose_provider_error(exc, provider=config.provider, model=config.model, context="tts")
