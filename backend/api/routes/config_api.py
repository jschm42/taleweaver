import logging
import os
import re
import time
import uuid
from typing import Any, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.settings_normalization import (
    DEFAULT_COMPLEX_MAX_TOKENS,
    DEFAULT_GENERATOR_MAX_TOKENS,
    DEFAULT_SMALL_MAX_TOKENS,
    TTS_MODEL_ALIASES,
)
from backend.api.routes.settings_normalization import (
    normalize_llm_settings as _normalize_llm_settings,
)
from backend.api.routes.settings_normalization import (
    normalize_t2i_settings as _normalize_t2i_settings,
)
from backend.api.routes.settings_normalization import (
    normalize_tts_settings as _normalize_tts_settings,
)
from backend.api.routes.tts_api import test_tts_connection_v2
from backend.core.api_keys import (
    SPEECH_KEY_PROVIDERS,
    PersonalKeyRequiredError,
    has_api_key,
    personal_key_message,
    resolve_api_key,
)
from backend.core.auth import get_current_admin, get_current_user
from backend.core.catalog_defaults import DEFAULT_IMAGE_STYLES, DEFAULT_TONES
from backend.core.comfyui import ComfySettings, ComfyTestOptions, default_edge
from backend.core.config import settings
from backend.core.custom_openai_diagnostics import connection_test_diagnostic
from backend.core.database import get_db
from backend.core.error_diagnostics import diagnose_provider_error
from backend.core.global_settings import (
    get_server_settings_for_update,
    read_server_settings,
    shared_game_settings,
)
from backend.core.llm_router import GameMasterLLM
from backend.core.llm_timeouts import default_timeouts_payload
from backend.core.model_capability_probe import run_capability_probes
from backend.core.model_speed_rating import speed_payload
from backend.core.models_config import (
    IMAGE_PROVIDERS,
    LLM_PROVIDERS,
    PREDEFINED_IMAGE_MODELS,
    PREDEFINED_LLM_MODELS,
    PREDEFINED_TTS_MODELS,
    TTS_PROVIDERS,
)
from backend.core.openrouter_route_report import route_payload
from backend.core.security import encryption_util
from backend.core.turn_key_preflight import missing_turn_keys
from backend.engine.audio.browser_tts import is_browser_provider
from backend.engine.audio.openai_compatible_tts import OPENAI_COMPATIBLE_PROVIDER
from backend.engine.audio.tts_engine import TTSEngine, TTSModelSwitchSuggestionError
from backend.engine.audio.tts_slots import slot_profile, slot_summaries
from backend.engine.media.asset_naming import asset_filename
from backend.engine.media.catalog_tile_image import (
    TileQuality,
    catalog_tile_model,
    catalog_tile_options,
    catalog_tile_prompt,
)
from backend.engine.media.media_engine import MediaEngine
from backend.models.user import User
from backend.services.model_discovery import clear_cache as clear_model_discovery_cache
from backend.utils.path_security import (
    ensure_within_base_dir,
    ensure_within_data_dir,
    safe_data_path,
    sanitize_path_component,
    validate_provider_url,
)

logger = logging.getLogger(__name__)

_MODEL_FETCH_LOG_COOLDOWN_SECONDS = 300.0
_MODEL_FETCH_LAST_LOGGED_AT: dict[str, float] = {}

router = APIRouter(prefix="/settings", tags=["Settings"])
print(f"DEBUG: Loading config_api module, router prefix: {router.prefix}")

_SAFE_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
_ALLOWED_CATALOG_TYPES = {"styles", "tones"}
_CATALOG_EXT_BY_CONTENT_TYPE = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower())
    return slug.strip("-") or "item"


def _sanitize_filename_component(value: str) -> Optional[str]:
    """Return a safe filename component for user-provided identifiers."""
    candidate = _slugify(value)
    if not candidate:
        return None
    if any(sep in candidate for sep in (os.sep, os.altsep) if sep):
        return None
    if candidate in {".", ".."} or ".." in candidate:
        return None
    if not re.fullmatch(r"[a-z0-9-]{1,64}", candidate):
        return None
    return candidate


def _sanitize_path_component(value: str) -> Optional[str]:
    """Return a safe single path segment, or None when invalid."""
    return sanitize_path_component(value)


def _ensure_within_data_dir(path: str) -> str:
    """Validate that path resolves inside DATA_DIR and return absolute path."""
    return ensure_within_data_dir(path)


def _safe_data_path(*parts: str) -> str:
    """Build a safe path rooted at DATA_DIR."""
    return safe_data_path(*parts)


def _sanitize_image_extension(filename: Optional[str]) -> str:
    """Return a safe image extension with png fallback."""
    if not filename or "." not in filename:
        return "png"
    ext = filename.rsplit(".", 1)[-1].strip().lower()
    return ext if ext in _SAFE_IMAGE_EXTENSIONS else "png"


def _extension_from_content_type(content_type: Optional[str]) -> str:
    """Resolve a safe image extension from content type with png fallback."""
    return _CATALOG_EXT_BY_CONTENT_TYPE.get((content_type or "").strip().lower(), "png")


def _route_error_response(operation: str, message: str, exc: Exception) -> dict[str, str]:
    """Log internal exception details while returning a generic client-safe message."""
    logger.exception("%s failed", operation, exc_info=exc)
    return {"status": "error", "message": message}


def _canonical_catalog_type(value: str) -> Optional[str]:
    """Return a canonical catalog type literal, or None when invalid."""
    cleaned = _sanitize_path_component(value)
    for allowed in ("styles", "tones"):
        if cleaned == allowed:
            return allowed
    return None


def _build_catalog_upload_path(
    catalog_type: str, target_id: str, original_filename: Optional[str]
) -> str:
    """Create a validated file path for uploaded catalog images."""
    safe_catalog_type = _canonical_catalog_type(catalog_type)
    if not safe_catalog_type:
        raise ValueError("Invalid catalog type.")

    catalog_dir = _safe_data_path("catalog", safe_catalog_type)
    os.makedirs(catalog_dir, exist_ok=True)

    ext = _sanitize_image_extension(original_filename)
    safe_target_id = _sanitize_filename_component(target_id)
    if not safe_target_id:
        raise ValueError("Invalid target id.")
    filename = f"{safe_target_id}_{uuid.uuid4().hex[:8]}.{ext}"
    return _ensure_within_data_dir(os.path.join(catalog_dir, filename))


def _default_image_styles_catalog() -> list[dict[str, Any]]:
    return [dict(item) for item in DEFAULT_IMAGE_STYLES]


def _default_tone_catalog() -> list[dict[str, Any]]:
    return [dict(item) for item in DEFAULT_TONES]


def _normalize_catalog(
    catalog: list[dict[str, Optional[Any]]], *, fallback: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not catalog:
        return fallback

    normalized: list[dict[str, Any]] = []
    for raw_item in catalog:
        if not isinstance(raw_item, dict):
            continue
        name = (raw_item.get("name") or "").strip()
        if not name:
            continue
        item_id = (raw_item.get("id") or "").strip() or _slugify(name)
        normalized.append(
            {
                "id": item_id,
                "name": name,
                "description": (raw_item.get("description") or "").strip(),
                "instruction": (raw_item.get("instruction") or "").strip(),
                "image_url": (raw_item.get("image_url") or None),
            }
        )

    return normalized or fallback


async def _fetch_ollama_models(ollama_url: Optional[str]) -> list[str]:
    """Return installed Ollama model names from the local Ollama daemon."""
    base_url = (ollama_url or "http://localhost:11434").rstrip("/")
    endpoint = f"{base_url}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(endpoint)
        response.raise_for_status()
        payload = response.json()

        models: list[str] = []
        for item in payload.get("models") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if name:
                models.append(name)

        return sorted(set(models))
    except (httpx.HTTPError, ValueError, TypeError):
        _log_model_fetch_failure_once_per_interval("ollama", endpoint)
        return []


async def _fetch_stable_diffusion_models(stable_diffusion_url: Optional[str]) -> list[str]:
    """Return available Stable Diffusion model checkpoints from local Automatic1111/Forge daemon."""
    base_url = (stable_diffusion_url or "http://127.0.0.1:7860").rstrip("/")
    endpoint = f"{base_url}/sdapi/v1/sd-models"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(endpoint)
        response.raise_for_status()
        payload = response.json()

        models: list[str] = ["default"]
        if isinstance(payload, list):
            for item in payload:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("title") or item.get("model_name") or "").strip()
                if name:
                    models.append(name)

        unique_models = ["default"]
        for m in sorted(set(models)):
            if m != "default":
                unique_models.append(m)
        return unique_models
    except (httpx.HTTPError, ValueError, TypeError):
        _log_model_fetch_failure_once_per_interval("stable_diffusion", endpoint)
        return ["default"]


def _parse_model_ids(payload: Any, dict_item_keys: tuple[str, ...]) -> list[str]:
    """Extracts model ids from `{"data": [...]}` or plain list payloads."""
    if isinstance(payload, dict):
        items, keys = payload.get("data") or [], dict_item_keys
    elif isinstance(payload, list):
        items, keys = payload, ("id", "name")
    else:
        return []
    model_ids = (
        str(next((item.get(k) for k in keys if item.get(k)), "") or "").strip()
        for item in items
        if isinstance(item, dict)
    )
    return sorted({model_id for model_id in model_ids if model_id})


async def _fetch_bearer_models(
    provider: str, endpoint: str, api_key: str, dict_item_keys: tuple[str, ...]
) -> list[str]:
    """GETs a /models endpoint with bearer auth; returns [] (logged) on failure."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(endpoint, headers={"Authorization": f"Bearer {api_key}"})
        response.raise_for_status()
        return _parse_model_ids(response.json(), dict_item_keys)
    except (httpx.HTTPError, ValueError, TypeError):
        _log_model_fetch_failure_once_per_interval(provider, endpoint)
        return []


async def _fetch_minimax_models(
    api_key: Optional[str], api_base: Optional[str] = None
) -> list[str]:
    """Return available model names from MiniMax API."""
    if not api_key:
        _log_model_fetch_failure_once_per_interval("minimax", "https://api.minimax.chat/v1")
        return []

    base_url = (api_base or "https://api.minimax.chat/v1").rstrip("/")
    return await _fetch_bearer_models("minimax", f"{base_url}/models", api_key, ("id",))


_OPENAI_COMPATIBLE_PROVIDERS = {
    "openai": {"default_base": "https://api.openai.com/v1", "env_key": "OPENAI_API_KEY"},
    "anthropic": {"default_base": "https://api.anthropic.com/v1", "env_key": "ANTHROPIC_API_KEY"},
    "google": {
        "default_base": "https://generativelanguage.googleapis.com/v1beta",
        "env_key": "GOOGLE_API_KEY",
    },
    "openrouter": {"default_base": "https://openrouter.ai/api/v1", "env_key": "OPENROUTER_API_KEY"},
    "deepseek": {"default_base": "https://api.deepseek.com/v1", "env_key": "DEEPSEEK_API_KEY"},
    "kimi": {"default_base": "https://api.moonshot.ai/v1", "env_key": "KIMI_API_KEY"},
    "opencode": {"default_base": "https://opencode.ai/zen/v1", "env_key": "OPENCODE_API_KEY"},
}


async def _fetch_openai_compatible_models(
    provider: str,
    api_key: Optional[str],
    api_base: Optional[str] = None,
) -> list[str]:
    """Return model names from any OpenAI-compatible /v1/models endpoint."""
    if provider not in _OPENAI_COMPATIBLE_PROVIDERS:
        return []
    default_base = _OPENAI_COMPATIBLE_PROVIDERS[provider]["default_base"]
    if not api_key:
        _log_model_fetch_failure_once_per_interval(provider, default_base)
        return []

    base_url = (api_base or default_base).rstrip("/")
    return await _fetch_bearer_models(provider, f"{base_url}/models", api_key, ("id", "name"))


def _safe_provider_url(url: Optional[str], *, default: Optional[str] = None) -> str:
    """Validate a user-supplied provider URL with a sensible default fallback.

    Raises HTTPException(400) on SSRF rejection or invalid format.
    """
    candidate = (url or default or "").strip()
    try:
        return validate_provider_url(candidate)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _log_model_fetch_failure_once_per_interval(provider: str, endpoint: str) -> None:
    """Rate-limit model-fetch failure logs to avoid flooding app logs while polling settings."""
    now = time.monotonic()
    last_logged = _MODEL_FETCH_LAST_LOGGED_AT.get(provider)
    if last_logged is not None and (now - last_logged) < _MODEL_FETCH_LOG_COOLDOWN_SECONDS:
        return

    _MODEL_FETCH_LAST_LOGGED_AT[provider] = now
    logger.info(
        "Could not fetch %s models from %s (suppressing repeated messages for %.0fs)",
        "Stable Diffusion" if provider == "stable_diffusion" else "Ollama",
        endpoint,
        _MODEL_FETCH_LOG_COOLDOWN_SECONDS,
    )


async def _build_available_constants(
    llm_settings: Optional[dict], t2i_settings: Optional[dict] = None
) -> dict[str, Any]:
    """Return available providers and model catalogs for the admin UI."""
    normalized_llm = _normalize_llm_settings(llm_settings)

    def _uses_ollama_llm(settings_payload: dict[str, Any]) -> bool:
        provider_fields = (
            "small_model_provider",
            "complex_model_provider",
            "generator_model_provider",
            "play_agent_model_provider",
            "compression_model_provider",
            "preferred_provider",
        )
        return any(
            str(settings_payload.get(field) or "").strip().lower() == "ollama"
            for field in provider_fields
        )

    predefined_llm_models = dict(PREDEFINED_LLM_MODELS)
    if _uses_ollama_llm(normalized_llm):
        ollama_models = await _fetch_ollama_models(normalized_llm.get("ollama_url"))
        if ollama_models:
            predefined_llm_models["ollama"] = ollama_models

    normalized_t2i = _normalize_t2i_settings(t2i_settings)
    uses_stable_diffusion = (
        normalized_t2i.get("simple_model_provider") == "stable_diffusion"
        or normalized_t2i.get("advanced_model_provider") == "stable_diffusion"
    )
    if uses_stable_diffusion:
        sd_models = await _fetch_stable_diffusion_models(normalized_t2i.get("stable_diffusion_url"))
    else:
        sd_models = ["default"]

    predefined_image_models = dict(PREDEFINED_IMAGE_MODELS)
    predefined_image_models["stable_diffusion"] = sd_models

    return {
        "llm_providers": LLM_PROVIDERS,
        "image_providers": IMAGE_PROVIDERS,
        "tts_providers": TTS_PROVIDERS,
        "predefined_llm_models": predefined_llm_models,
        "predefined_image_models": predefined_image_models,
        "default_request_timeouts": default_timeouts_payload(),
    }


def _normalize_game_settings(game_settings: Optional[dict]) -> dict:
    # The clock format is a player preference now (User.game_settings["clock_format"]).
    normalized = {
        key: value
        for key, value in (game_settings or {}).items()
        if key not in ("clock_24h", "date_format")
    }
    if "whisper_model" not in normalized:
        normalized["whisper_model"] = "tiny"
    if "talewyrd_enabled" not in normalized:
        normalized["talewyrd_enabled"] = True
    return normalized


def _is_llm_configured(user: User, db_keys: dict) -> bool:
    llm = _normalize_llm_settings(user.llm_settings)
    small_provider = llm.get("small_model_provider", "openai")
    complex_provider = llm.get("complex_model_provider", "openai")
    small_model = llm.get("small_model")
    complex_model = llm.get("complex_model")

    def has_key(provider, pass_prefix=""):
        if provider == "custom_openai":
            per_pass = llm.get(f"{pass_prefix}custom_openai_url") if pass_prefix else None
            return bool(per_pass or llm.get("custom_openai_url"))
        if provider == "ollama":
            return True
        return has_api_key(db_keys, provider)

    return all(
        [
            has_key(small_provider, "small_"),
            bool(small_model),
            has_key(complex_provider, "complex_"),
            bool(complex_model),
        ]
    )


def _is_t2i_configured(user: User, db_keys: dict) -> bool:
    t2i = _normalize_t2i_settings(user.t2i_settings)
    simple_provider = t2i.get("simple_model_provider", "openai")
    simple_model = t2i.get("simple_model")

    def has_key(provider):
        if provider in ("ollama", "stable_diffusion", "comfyui"):
            return True
        return has_api_key(db_keys, provider)

    return has_key(simple_provider) and bool(simple_model)


def _resolve_provider_api_key(provider: str, encrypted_keys: Optional[dict]) -> Optional[str]:
    """The caller's key for ``provider`` per the key policy; ``None`` when unavailable."""
    try:
        return resolve_api_key(encrypted_keys, provider)
    except PersonalKeyRequiredError:
        return None


class ApiKeyPayload(BaseModel):
    provider: str
    api_key: str


CustomResponseFormat = Literal["prompt", "json_object", "json_schema"]


class SettingsPayload(BaseModel):
    small_model: str
    small_model_provider: str
    small_max_tokens: int = DEFAULT_SMALL_MAX_TOKENS
    small_enable_thinking: bool = False
    small_max_thinking_tokens: int = 1024
    small_openrouter_provider: Optional[str] = ""

    complex_model: str
    complex_model_provider: str
    complex_max_tokens: int = DEFAULT_COMPLEX_MAX_TOKENS
    complex_enable_thinking: bool = False
    complex_max_thinking_tokens: int = 1024
    complex_openrouter_provider: Optional[str] = ""

    generator_model: Optional[str] = ""
    generator_model_provider: Optional[str] = "openai"
    generator_max_tokens: int = DEFAULT_GENERATOR_MAX_TOKENS
    generator_enable_thinking: bool = False
    generator_max_thinking_tokens: int = 1024
    generator_openrouter_provider: Optional[str] = ""

    play_agent_model: Optional[str] = ""
    play_agent_model_provider: Optional[str] = "openai"
    play_agent_monkey_mode: bool = False
    play_agent_allow_walkthrough: bool = True
    play_agent_step_by_step: bool = False
    play_agent_openrouter_provider: Optional[str] = ""
    play_agent_personality: Optional[str] = "casual"
    play_agent_custom_personality: Optional[str] = ""

    compression_model: Optional[str] = ""
    compression_model_provider: Optional[str] = "openai"
    compression_max_tokens: int = 4096
    compression_openrouter_provider: Optional[str] = ""

    turns_before_compacting: int = 10
    enable_history_compression: bool = True

    preferred_provider: str  # Legacy
    openrouter_provider: Optional[str] = ""
    ollama_url: Optional[str] = None
    minimax_url: Optional[str] = None
    custom_openai_url: str = ""
    small_custom_openai_url: Optional[str] = ""
    complex_custom_openai_url: Optional[str] = ""
    generator_custom_openai_url: Optional[str] = ""
    play_agent_custom_openai_url: Optional[str] = ""
    compression_custom_openai_url: Optional[str] = ""
    custom_openai_timeout: int = Field(default=300, ge=1, le=3600)
    custom_openai_response_format: CustomResponseFormat = "prompt"
    # Per-pass timeout of all other providers; None uses the server default.
    small_request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    complex_request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    generator_request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    play_agent_request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    compression_request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    # Per-pass endpoint options; None inherits the shared value above.
    small_custom_openai_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    complex_custom_openai_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    generator_custom_openai_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    play_agent_custom_openai_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    compression_custom_openai_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    small_custom_openai_response_format: Optional[CustomResponseFormat] = None
    complex_custom_openai_response_format: Optional[CustomResponseFormat] = None
    generator_custom_openai_response_format: Optional[CustomResponseFormat] = None
    play_agent_custom_openai_response_format: Optional[CustomResponseFormat] = None
    compression_custom_openai_response_format: Optional[CustomResponseFormat] = None


class T2ISettingsPayload(ComfySettings):
    simple_model: str
    simple_model_provider: str
    advanced_model: str
    advanced_model_provider: str
    provider: str  # Legacy
    ollama_url: Optional[str] = None
    stable_diffusion_url: Optional[str] = None
    lumigen_url: Optional[str] = None
    lumigen_timeout: Optional[int] = Field(default=None, ge=5, le=3600)
    lumigen_profile: Optional[str] = None
    lumigen_categories: Optional[list[str]] = None
    simple_lumigen_profile: Optional[str] = None
    advanced_lumigen_profile: Optional[str] = None
    simple_lumigen_categories: Optional[list[str]] = None
    advanced_lumigen_categories: Optional[list[str]] = None
    width: Optional[int] = None
    height: Optional[int] = None
    steps: Optional[int] = None
    cfg_scale: Optional[float] = None
    simple_steps: Optional[int] = None
    simple_cfg_scale: Optional[float] = None
    advanced_steps: Optional[int] = None
    advanced_cfg_scale: Optional[float] = None
    simple_sampler_name: Optional[str] = None
    simple_scheduler: Optional[str] = None
    advanced_sampler_name: Optional[str] = None
    advanced_scheduler: Optional[str] = None
    simple_min_long_edge: Optional[int] = None
    advanced_min_long_edge: Optional[int] = None
    seed: Optional[int] = None
    image_format: Optional[str] = "webp"
    image_quality: Optional[int] = 85
    negative_prompt: Optional[str] = None
    scene_model_quality: Optional[str] = "advanced"
    profile_model_quality: Optional[str] = "advanced"
    protagonist_model_quality: Optional[str] = "advanced"
    asset_model_quality: Optional[str] = "simple"


class GameSettingsPayload(BaseModel):
    whisper_model: Optional[str] = None
    talewyrd_enabled: Optional[bool] = None


class TTSSlotPayload(BaseModel):
    """Speech setup of one slot (the dialogue slot); server-wide values stay in TTSSettingsPayload."""

    provider: str = "google"
    selected_model: str = "gemini-3.8-flash-tts"
    selected_voice: str = "Puck"
    elevenlabs_voice_id: str = ""
    custom_openai_voice: str = Field(default="", max_length=200)
    custom_openai_format: str = Field(default="mp3", max_length=8)
    custom_openai_instructions: str = Field(default="", max_length=2000)
    browser_voice: str = Field(default="", max_length=200)
    browser_character_voices: list[str] = Field(default_factory=list, max_length=40)
    use_vocal_tags: bool = True
    use_streaming: bool = False


class TTSSettingsPayload(BaseModel):
    enabled: bool = False
    # The top-level speech setup is the Game Master (narration) slot.
    provider: str = "google"
    selected_model: str = "gemini-3.8-flash-tts"
    selected_voice: str = "Puck"
    elevenlabs_voice_id: str = ""
    custom_openai_url: str = Field(default="", max_length=500)
    custom_openai_voice: str = Field(default="", max_length=200)
    custom_openai_format: str = Field(default="mp3", max_length=8)
    custom_openai_instructions: str = Field(default="", max_length=2000)
    browser_voice: str = Field(default="", max_length=200)
    browser_character_voices: list[str] = Field(default_factory=list, max_length=40)
    use_vocal_tags: bool = True
    use_streaming: bool = False
    auto_speak: bool = True
    voice_list: list[str] = Field(default_factory=list)
    voice_catalog: list[dict[str, Optional[str]]] = None
    speech_rate: float = 1.0
    # Spoken character lines use their own setup while this is on.
    use_separate_dialogue: bool = False
    dialogue: Optional[TTSSlotPayload] = None


class CatalogTilePayload(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    instruction: Optional[str] = None
    image_url: Optional[str] = None


class CatalogUpdatePayload(BaseModel):
    items: list[CatalogTilePayload]


class CatalogGeneratePayload(BaseModel):
    target_id: str
    catalog_type: str  # 'styles' or 'tones'
    prompt: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    instruction: Optional[str] = None
    quality: TileQuality = "simple"


def _usable_tts_providers(user: User, tts_settings: dict[str, Any]) -> list[str]:
    """TTS providers the caller may pick in-game: key available per key policy, or keyless."""
    usable: list[str] = []
    for provider in TTS_PROVIDERS:
        provider_id = str(provider["id"]).lower()
        if provider_id == "browser":
            usable.append(provider_id)
        elif provider_id == OPENAI_COMPATIBLE_PROVIDER:
            if str(tts_settings.get("custom_openai_url") or "").strip():
                usable.append(provider_id)
        elif has_api_key(user.encrypted_api_keys, provider_id):
            usable.append(provider_id)
    return usable


@router.get("")
async def get_settings(
    include_available_constants: bool = True,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns the current settings (sanitized keys)."""
    user = current_user
    server = await read_server_settings(db)

    def get_keys_status(db_keys):
        status = {}
        all_providers = (
            {p["id"] for p in LLM_PROVIDERS}
            | {p["id"] for p in IMAGE_PROVIDERS}
            | {p["id"] for p in TTS_PROVIDERS}
            | {p["id"] for p in SPEECH_KEY_PROVIDERS}
        )
        for p in all_providers:
            # Check environment first
            if settings.get_env_api_key(p):
                status[p] = {"masked": "********", "is_env": True}
            elif db_keys and p in db_keys:
                status[p] = {"masked": "********", "is_env": False}
        return status

    normalized_llm_settings = _normalize_llm_settings(user.llm_settings)
    normalized_tts_settings = _normalize_tts_settings(user.tts_settings)
    available_constants = (
        await _build_available_constants(normalized_llm_settings, user.t2i_settings)
        if include_available_constants
        else {
            "llm_providers": LLM_PROVIDERS,
            "image_providers": IMAGE_PROVIDERS,
            "tts_providers": TTS_PROVIDERS,
            "predefined_llm_models": dict(PREDEFINED_LLM_MODELS),
            "predefined_image_models": dict(PREDEFINED_IMAGE_MODELS),
        }
    )

    return {
        "app_version": settings.APP_VERSION,
        "keys": get_keys_status(server.encrypted_api_keys),
        "llm_settings": normalized_llm_settings,
        "t2i_settings": _normalize_t2i_settings(user.t2i_settings),
        "is_llm_configured": _is_llm_configured(user, user.encrypted_api_keys),
        "is_t2i_configured": _is_t2i_configured(user, user.encrypted_api_keys),
        # Chat passes this user cannot run (own key required / provider disabled).
        "missing_personal_keys": missing_turn_keys(user),
        "image_styles_catalog": _normalize_catalog(
            user.image_styles_catalog,
            fallback=_default_image_styles_catalog(),
        ),
        "tone_catalog": _normalize_catalog(
            user.tone_catalog,
            fallback=_default_tone_catalog(),
        ),
        "game_settings": _normalize_game_settings(server.game_settings),
        "tts_settings": normalized_tts_settings,
        # Per-slot behaviour of the speech setup (narration / dialogue) for the clients.
        "tts_slots": slot_summaries(normalized_tts_settings),
        # Providers a player can pick in the in-game Sound tab.
        "available_tts_providers": _usable_tts_providers(user, normalized_tts_settings),
        "available_constants": available_constants,
    }


@router.get("/ollama-models")
async def get_ollama_models(
    ollama_url: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Return installed Ollama model names for the configured Ollama endpoint.

    Requires authentication. ``ollama_url`` is validated against SSRF
    (loopback/RFC1918 rejected unless ALLOW_PRIVATE_NETWORK_MODELS=true).
    """
    validated_url = _safe_provider_url(ollama_url, default="http://localhost:11434")
    return {"models": await _fetch_ollama_models(validated_url)}


@router.get("/stable-diffusion-models")
async def get_stable_diffusion_models(
    stable_diffusion_url: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Return available Stable Diffusion checkpoints for the configured endpoint.

    Requires authentication. ``stable_diffusion_url`` is validated against SSRF.
    """
    validated_url = _safe_provider_url(stable_diffusion_url, default="http://127.0.0.1:7860")
    return {"models": await _fetch_stable_diffusion_models(validated_url)}


@router.get("/minimax-models")
async def get_minimax_models(
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return available MiniMax model names for the configured endpoint."""
    if not api_key:
        api_key = _resolve_provider_api_key("minimax", current_user.encrypted_api_keys)

    try:
        validated_base = validate_provider_url(api_base or settings.MINIMAX_API_BASE)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"models": await _fetch_minimax_models(api_key, validated_base)}


async def _resolve_provider_api_key_for_models(
    db: AsyncSession, current_user: User, provider: str
) -> Optional[str]:
    """The caller's key for ``provider`` (personal, env or server key, per key policy)."""
    _ = db
    return _resolve_provider_api_key(provider, current_user.encrypted_api_keys)


@router.get("/llm-models")
async def get_llm_models(
    provider: str,
    api_base: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return available model names for any OpenAI-compatible LLM provider."""
    provider_lower = provider.lower()
    if provider_lower == "custom_openai":
        from backend.core.custom_openai import discover_models

        if current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator access required.")
        user = current_user
        base = api_base or (user.llm_settings or {}).get("custom_openai_url", "")
        key = await _resolve_provider_api_key_for_models(db, current_user, "custom_openai")
        return {"models": await discover_models(base, key)}
    if provider_lower == "minimax":
        api_key = await _resolve_provider_api_key_for_models(db, current_user, "minimax")
        try:
            validated_base = validate_provider_url(api_base or settings.MINIMAX_API_BASE)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        models = await _fetch_minimax_models(api_key, validated_base)
    elif provider_lower in _OPENAI_COMPATIBLE_PROVIDERS:
        api_key = await _resolve_provider_api_key_for_models(db, current_user, provider_lower)
        default_base = _OPENAI_COMPATIBLE_PROVIDERS[provider_lower]["default_base"]
        try:
            validated_base = validate_provider_url(api_base or default_base)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        models = await _fetch_openai_compatible_models(provider_lower, api_key, validated_base)
    else:
        raise HTTPException(
            status_code=400, detail=f"Model discovery not supported for provider '{provider}'."
        )
    return {"models": models}


@router.post("/keys")
async def update_api_key(
    payload: ApiKeyPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Saves an encrypted API key for the authenticated server."""
    provider_lower = payload.provider.lower()

    # Block updates for environment-configured keys
    if settings.get_env_api_key(provider_lower):
        raise HTTPException(
            status_code=403,
            detail=f"The API key for {payload.provider} is managed via environment variables and cannot be modified here.",
        )

    server = await get_server_settings_for_update(db)

    normalized_api_key = (payload.api_key or "").strip()
    if (
        len(normalized_api_key) >= 2
        and normalized_api_key[0] == normalized_api_key[-1]
        and normalized_api_key[0] in {'"', "'"}
    ):
        normalized_api_key = normalized_api_key[1:-1].strip()

    if not normalized_api_key:
        raise HTTPException(status_code=400, detail="API key cannot be empty.")

    encrypted_key = encryption_util.encrypt_key(normalized_api_key)

    current_keys = server.encrypted_api_keys or {}
    new_keys = dict(current_keys)
    new_keys[provider_lower] = encrypted_key
    server.encrypted_api_keys = new_keys

    await db.commit()
    clear_model_discovery_cache()
    return {"status": "success", "message": f"{payload.provider} key saved securely."}


@router.delete("/keys/{provider}")
async def delete_api_key(
    provider: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Deletes an encrypted API key for the authenticated server."""
    provider_lower = provider.lower()
    logger.info("[Admin] Deleting API key for provider: %s (lower: %s)", provider, provider_lower)

    # Block deletion for environment-configured keys
    if settings.get_env_api_key(provider_lower):
        logger.warning("[Admin] Blocked deletion of env key: %s", provider_lower)
        raise HTTPException(
            status_code=403,
            detail=f"The API key for {provider} is managed via environment variables and cannot be deleted here.",
        )

    server = await get_server_settings_for_update(db)

    current_keys = server.encrypted_api_keys or {}
    logger.info("[Admin] Current API key count in DB: %d", len(current_keys))

    if provider_lower not in current_keys:
        logger.error("[Admin] Key not found for provider: %s", provider_lower)
        raise HTTPException(status_code=404, detail=f"No key found for {provider}.")

    new_keys = dict(current_keys)
    del new_keys[provider_lower]
    server.encrypted_api_keys = new_keys

    await db.commit()
    clear_model_discovery_cache()
    logger.info("[Admin] Successfully removed key for %s", provider_lower)
    return {"status": "success", "message": f"{provider} key removed."}


@router.post("/llm")
async def update_llm_settings(
    payload: SettingsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the LLM model preferences."""
    server = await get_server_settings_for_update(db)

    from backend.core.custom_openai import validate_custom_url

    if payload.custom_openai_url:
        payload.custom_openai_url = validate_custom_url(payload.custom_openai_url)
    for pass_key in ("small", "complex", "generator", "play_agent", "compression"):
        field = f"{pass_key}_custom_openai_url"
        val = getattr(payload, field, None)
        if val:
            setattr(payload, field, validate_custom_url(val))
    server.llm_settings = _normalize_llm_settings(payload.model_dump())
    await db.commit()
    return {"status": "success", "message": "LLM settings updated."}


@router.post("/t2i")
async def update_t2i_settings(
    payload: T2ISettingsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the Text-to-Image model preferences."""
    server = await get_server_settings_for_update(db)

    server.t2i_settings = _normalize_t2i_settings(payload.model_dump())
    await db.commit()
    return {"status": "success", "message": "Image generation settings updated."}


@router.post("/tts")
async def update_tts_settings(
    payload: TTSSettingsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the TTS settings."""
    server = await get_server_settings_for_update(db)

    # Use full model dump to capture all fields from the UI, then normalize.
    server.tts_settings = _normalize_tts_settings(payload.model_dump())

    await db.commit()
    return {"status": "success", "message": "TTS settings updated."}


class TestLLMPayload(BaseModel):
    model: str
    provider: str
    ollama_url: Optional[str] = None
    openrouter_provider: Optional[str] = None
    custom_openai_url: Optional[str] = None
    custom_openai_timeout: Optional[int] = None
    custom_openai_response_format: Optional[str] = None
    request_timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    pass_key: Optional[str] = None
    # Run the pass-specific capability probes instead of the plain connection test.
    capabilities: bool = False


def _build_test_llm_settings(old_settings: dict, payload: TestLLMPayload) -> dict:
    """Inject temporary connection parameters for the test run without mutating original settings."""
    temp = dict(old_settings)
    if payload.provider == "ollama" and payload.ollama_url:
        temp["ollama_url"] = payload.ollama_url
    if payload.provider == "openrouter" and payload.openrouter_provider is not None:
        temp["small_openrouter_provider"] = payload.openrouter_provider
        temp["complex_openrouter_provider"] = payload.openrouter_provider
        temp["openrouter_provider"] = payload.openrouter_provider
    if payload.provider == "custom_openai":
        _apply_custom_openai_test_overrides(temp, payload)
    if payload.pass_key:
        temp[f"{payload.pass_key}_request_timeout"] = payload.request_timeout
    return temp


WIZARD_PASS_ROLES = {
    "wizard-llm-story": "complex",
    "wizard-llm-fast": "small",
}


def _apply_custom_openai_test_overrides(settings_dict: dict, payload: TestLLMPayload) -> None:
    """Apply per-pass and global overrides for a custom OpenAI test probe."""
    override_keys = [payload.pass_key] if payload.pass_key else []
    wizard_role = WIZARD_PASS_ROLES.get(payload.pass_key)
    if wizard_role:
        override_keys.append(wizard_role)
    if payload.custom_openai_url:
        settings_dict["custom_openai_url"] = payload.custom_openai_url
        for key in override_keys:
            settings_dict[f"{key}_custom_openai_url"] = payload.custom_openai_url
    if payload.custom_openai_timeout:
        settings_dict["custom_openai_timeout"] = payload.custom_openai_timeout
        for key in override_keys:
            settings_dict[f"{key}_custom_openai_timeout"] = payload.custom_openai_timeout
    if payload.custom_openai_response_format:
        settings_dict["custom_openai_response_format"] = payload.custom_openai_response_format
        for key in override_keys:
            settings_dict[f"{key}_custom_openai_response_format"] = (
                payload.custom_openai_response_format
            )


async def _execute_test_probe(gm: GameMasterLLM, payload: TestLLMPayload) -> str:
    """Execute a structured test for mechanics passes or a creative prose test for narration passes."""
    is_prose_pass = payload.pass_key in ("complex", "compression", "wizard-llm-story")
    if payload.provider == "custom_openai":
        from backend.core.custom_openai import test_connection

        return await test_connection(gm, payload.model, structured=not is_prose_pass)

    return await gm.aexecute_simple_task(
        system_prompt="You are a helpful RPG assistant.",
        user_prompt="Say 'TaleWeaver connection test successful!' in a fantasy style.",
        model=payload.model,
    )


@router.post("/test-llm")
async def test_llm_connection(
    payload: TestLLMPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Tests the connection to an LLM provider with a simple prompt and measures latency."""
    user = current_user
    old_settings = user.llm_settings or {}
    user.llm_settings = _build_test_llm_settings(old_settings, payload)

    import time

    test_stage = "configuration"
    try:
        model_cat = (
            payload.pass_key
            if payload.pass_key in ("small", "complex", "generator", "play_agent", "compression")
            else WIZARD_PASS_ROLES.get(payload.pass_key, "small")
        )
        gm = GameMasterLLM(user, provider=payload.provider, model_category=model_cat)
        test_stage = "request_or_response"
        if payload.capabilities:
            return await run_capability_probes(gm, payload.model, model_cat)
        start_time = time.perf_counter()
        response = await _execute_test_probe(gm, payload)
        end_time = time.perf_counter()
        latency = round(end_time - start_time, 2)
        if not (response or "").strip():
            return {
                "status": "error",
                "message": (
                    f"Model '{payload.model}' returned no visible text (it likely spent its output "
                    "budget on internal thinking). Enable Reasoning / Thinking Mode or increase "
                    "Max Thinking Tokens."
                ),
            }
        speed = speed_payload(model_cat, latency)
        return {
            "status": "success",
            "message": f"{response} · {speed['label']}.",
            "response_time": latency,
            "speed": speed,
            "routing": route_payload(gm),
        }
    except Exception as exc:
        diag = (
            connection_test_diagnostic(exc, stage=test_stage, model=payload.model)
            if payload.provider == "custom_openai"
            else diagnose_provider_error(
                exc, provider=payload.provider, model=payload.model, context="llm"
            )
        )
        logger.warning("LLM connection test failed for provider '%s': %s", payload.provider, exc)
        return {"status": "error", "message": diag}
    finally:
        user.llm_settings = old_settings


class TestVisionPayload(ComfyTestOptions):
    model: str
    provider: str
    ollama_url: Optional[str] = None
    stable_diffusion_url: Optional[str] = None
    lumigen_url: Optional[str] = None
    lumigen_timeout: Optional[int] = Field(default=None, ge=5, le=3600)
    lumigen_profile: Optional[str] = None
    lumigen_categories: Optional[list[str]] = None
    simple_lumigen_profile: Optional[str] = None
    advanced_lumigen_profile: Optional[str] = None
    simple_lumigen_categories: Optional[list[str]] = None
    advanced_lumigen_categories: Optional[list[str]] = None
    steps: Optional[int] = None
    cfg_scale: Optional[float] = None
    sampler_name: Optional[str] = None
    scheduler: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    min_long_edge: Optional[int] = None


_LOCAL_IMAGE_PROVIDERS = ("ollama", "stable_diffusion", "comfyui")


def _resolve_vision_api_key(
    user: User, provider_key: str, provider_name: str
) -> tuple[Optional[str], Optional[dict]]:
    """Returns (api_key, error_response); local providers need no key."""
    if provider_key in _LOCAL_IMAGE_PROVIDERS:
        return None, None
    try:
        api_key = resolve_api_key(user.encrypted_api_keys, provider_key)
    except PersonalKeyRequiredError as exc:
        return None, {
            "status": "error",
            "message": personal_key_message(exc.provider, exc.reason),
        }
    if not api_key:
        return None, {"status": "error", "message": f"No API key configured for {provider_name}."}
    return api_key, None


def _build_vision_provider_options(payload: "TestVisionPayload", provider_key: str) -> dict:
    options: dict[str, Any] = {}
    if provider_key == "comfyui":
        options.update(ComfyTestOptions.model_validate(payload.model_dump()).model_dump())
    for key in (
        "ollama_url",
        "stable_diffusion_url",
        "lumigen_url",
        "lumigen_profile",
        "sampler_name",
        "scheduler",
    ):
        if getattr(payload, key):
            options[key] = getattr(payload, key)
    for key in ("steps", "cfg_scale", "lumigen_timeout", "lumigen_categories"):
        if getattr(payload, key) is not None:
            options[key] = getattr(payload, key)
    if provider_key == "lumigen":
        options.setdefault("aspect_ratio", "4:5")

    # Test vision generates a wizard portrait (CHARACTER/4:5 aspect ratio)
    if provider_key in _LOCAL_IMAGE_PROVIDERS and not payload.width and not payload.height:
        min_long_edge = payload.min_long_edge or (
            default_edge(options) if provider_key == "comfyui" else 1024
        )
        width, height = MediaEngine._resolve_sd_dimensions("CHARACTER", min_long_edge)
        options["width"] = width
        options["height"] = height
        return options

    for key in ("width", "height"):
        if getattr(payload, key) is not None:
            options[key] = getattr(payload, key)
    return options


@router.post("/test-vision")
async def test_vision_connection(
    payload: TestVisionPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Tests the connection to an image provider by generating a wizard portrait.

    Admin only: the payload may name provider endpoints (``lumigen_url``, ``comfyui_url``,
    ...) and the request is sent there with the server's API key, so a regular user must
    not be able to point it at a host of their choice (SSRF / key exfiltration).
    """
    user = current_user
    provider_key = payload.provider.lower()
    api_key, error_response = _resolve_vision_api_key(user, provider_key, payload.provider)
    if error_response:
        return error_response

    try:
        test_dir = _safe_data_path("scratch", "test_connection")
        os.makedirs(test_dir, exist_ok=True)
        img_url = await MediaEngine.generate_image(
            prompt="A Wizard portrait",
            model=payload.model,
            api_key=api_key,
            provider=payload.provider,
            target_dir=test_dir,
            provider_options=_build_vision_provider_options(payload, provider_key),
        )
        if img_url:
            return {
                "status": "success",
                "message": "Image generation successful!",
                "image_url": img_url,
            }
        return {"status": "error", "message": "Image generation failed."}
    except Exception as exc:
        diag = diagnose_provider_error(
            exc, provider=payload.provider, model=payload.model, context="vision"
        )
        logger.warning("Vision connection test failed for provider '%s': %s", payload.provider, exc)
        return {"status": "error", "message": diag}


@router.post("/test-tts")
async def test_tts_connection(
    slot: str = "narration",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generates a short test sentence to verify the TTS setup of one slot."""
    tts_settings = current_user.tts_settings or {}
    profile = slot_profile(tts_settings, slot)
    provider = str(profile.get("provider", "google")).lower()
    if provider == OPENAI_COMPATIBLE_PROVIDER:
        return await test_tts_connection_v2(slot=slot, db=db, current_user=current_user)
    if is_browser_provider(provider):
        # The client plays the sample with its own speech synthesis.
        return {"status": "success", "browser": True, "message": "Browser voice"}
    return await _test_keyed_tts_provider(current_user, provider, profile)


async def _test_keyed_tts_provider(
    user: User, provider: str, profile: Optional[dict[str, Any]] = None
) -> dict:
    """Test sentence for the providers that need an API key (Gemini, ElevenLabs)."""
    tts_settings = profile if profile is not None else (user.tts_settings or {})
    api_key = None
    if provider != "qwen":
        try:
            api_key = resolve_api_key(user.encrypted_api_keys, provider)
        except PersonalKeyRequiredError as exc:
            return {
                "status": "error",
                "message": personal_key_message(exc.provider, exc.reason),
            }

        if not api_key:
            return {
                "status": "error",
                "message": f"No API key configured for TTS provider '{provider.capitalize()}'.",
            }

    test_text = "Tale Weaver connection test successful! The journey begins now."

    try:
        audio_url = await TTSEngine.generate_speech(
            text=test_text,
            provider=provider,
            voice=tts_settings.get("selected_voice", "Puck"),
            elevenlabs_voice_id=tts_settings.get("elevenlabs_voice_id", ""),
            use_vocal_tags=tts_settings.get("use_vocal_tags", True),
            api_key=api_key,
            model_name=TTS_MODEL_ALIASES.get(
                str(tts_settings.get("selected_model", "gemini-3.8-flash-tts") or "").strip(),
                str(tts_settings.get("selected_model", "gemini-3.8-flash-tts") or "").strip(),
            ),
        )
        if not audio_url:
            return {"status": "error", "message": "Failed to generate test audio."}
        return {"status": "success", "audio_url": audio_url}
    except TTSModelSwitchSuggestionError:
        return {
            "status": "error",
            "message": "The selected TTS model is currently unavailable. Please choose a different model and try again.",
        }
    except Exception as exc:
        diag = diagnose_provider_error(exc, provider=provider, context="tts")
        logger.warning("TTS connection test failed for provider '%s': %s", provider, exc)
        return {"status": "error", "message": diag}


@router.post("/image-styles")
async def update_image_styles_catalog(
    payload: CatalogUpdatePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the admin-managed image styles catalog for adventure generation."""
    server = await get_server_settings_for_update(db)

    raw_items = [item.model_dump() for item in payload.items]
    server.image_styles_catalog = _normalize_catalog(
        raw_items, fallback=_default_image_styles_catalog()
    )
    await db.commit()
    return {"status": "success", "message": "Image styles catalog updated."}


@router.post("/tones")
async def update_tone_catalog(
    payload: CatalogUpdatePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the admin-managed tone catalog for world generation."""
    server = await get_server_settings_for_update(db)

    raw_items = [item.model_dump() for item in payload.items]
    server.tone_catalog = _normalize_catalog(raw_items, fallback=_default_tone_catalog())
    await db.commit()
    return {"status": "success", "message": "Tone catalog updated."}


@router.post("/catalog/generate")
async def generate_catalog_image(
    payload: CatalogGeneratePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generates an image for a catalog tile (style or tone)."""
    user = current_user

    t2i = user.t2i_settings or {}
    provider, model = catalog_tile_model(t2i, payload.quality)

    if not model:
        label = "High-Fidelity Model" if payload.quality == "advanced" else "Simple Model"
        return {
            "status": "error",
            "message": f"The '{label}' for image generation is not configured. Please set it in Visual Preferences.",
        }

    api_key = _resolve_provider_api_key(provider, user.encrypted_api_keys)
    if provider not in ("ollama", "stable_diffusion", "comfyui") and not api_key:
        return {"status": "error", "message": f"No API key for {provider}"}

    try:
        catalog_type = _canonical_catalog_type(payload.catalog_type)
        if not catalog_type:
            return {"status": "error", "message": "Invalid catalog type."}

        safe_target_id = _sanitize_filename_component(payload.target_id) or "tile"
        catalog_dir = _safe_data_path("catalog", catalog_type)
        os.makedirs(catalog_dir, exist_ok=True)

        base_prompt = payload.prompt or catalog_tile_prompt(
            catalog_type,
            payload.name or safe_target_id.replace("-", " "),
            payload.description,
            payload.instruction,
        )

        img_url = await MediaEngine.generate_image(
            prompt=base_prompt,
            model=model,
            api_key=api_key,
            provider=provider,
            target_dir=catalog_dir,
            filename=asset_filename(safe_target_id, t2i.get("image_format")),
            provider_options=catalog_tile_options(t2i, provider, payload.quality),
        )

        logger.info("Catalog generate result for '%s': img_url=%r", payload.target_id, img_url)
        if img_url:
            return {"status": "success", "image_url": img_url}
        else:
            return {
                "status": "error",
                "message": "Generation failed: The provider returned no image data. Check your API logs or model configuration.",
            }
    except (ValueError, RuntimeError, TypeError) as exc:
        return _route_error_response(
            "Catalog image generation",
            "Generation failed. Check provider settings and server logs.",
            exc,
        )


@router.post("/catalog/upload")
async def upload_catalog_image(
    catalog_type: str = Form(...),
    target_id: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Uploads a manual image for a catalog tile."""
    _ = db
    _ = current_user
    if not re.match(r"^[a-zA-Z0-9_-]{1,64}$", catalog_type):
        raise HTTPException(status_code=400, detail="Invalid catalog type format.")
    if not re.match(r"^[a-zA-Z0-9_-]{1,128}$", target_id):
        raise HTTPException(status_code=400, detail="Invalid target ID format.")
    try:
        safe_ext = _extension_from_content_type(file.content_type)
        filepath = _build_catalog_upload_path(catalog_type, target_id, f"upload.{safe_ext}")

        safe_filepath = _ensure_within_data_dir(filepath)
        safe_parent_dir = _ensure_within_data_dir(os.path.dirname(safe_filepath))
        safe_filepath = ensure_within_base_dir(safe_filepath, safe_parent_dir)
        # Re-verify containment at the sink so the taint analysis trusts the path.
        data_root = os.path.realpath(settings.DATA_DIR)
        if os.path.commonpath([os.path.realpath(safe_filepath), data_root]) != data_root:
            raise ValueError("Invalid filepath: escapes DATA_DIR.")
        with open(safe_filepath, "wb") as f:
            f.write(await file.read())

        rel_path = os.path.relpath(safe_filepath, settings.DATA_DIR).replace("\\", "/")
        return {"status": "success", "image_url": f"/data/{rel_path}"}
    except (ValueError, RuntimeError, TypeError) as exc:
        return _route_error_response(
            "Catalog image upload",
            "Upload failed. Verify the catalog type and file, then try again.",
            exc,
        )


@router.post("/game")
async def update_game_settings(
    payload: GameSettingsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Updates the general game preferences (merging partial payloads cleanly)."""
    server = await get_server_settings_for_update(db)
    merged = _normalize_game_settings(server.game_settings)
    merged.update(payload.model_dump(exclude_none=True))
    server.game_settings = shared_game_settings(merged)
    await db.commit()
    return {"status": "success", "message": "Game settings updated."}


@router.get("/tts/elevenlabs-models")
async def get_elevenlabs_models():
    """Returns a list of available ElevenLabs models from central config."""
    models = PREDEFINED_TTS_MODELS.get("elevenlabs", [])
    # Return in the format expected by frontend: {model_id, name}
    return [{"model_id": m["id"], "name": m["name"]} for m in models]
