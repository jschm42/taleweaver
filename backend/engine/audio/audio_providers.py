"""Audio providers: one ``render`` entry point for ComfyUI workflows, Google Lyria, Suno MCP and
ElevenLabs music.

Every render (session audio, editor scene audio, admin test) goes through ``render_exclusive``,
which limits how many renders run at once per provider: ComfyUI one (a local GPU), Lyria, Suno
and ElevenLabs a few parallel API calls. Each render is logged as ``audio.render`` for the telemetry tools.
"""

from __future__ import annotations

import asyncio
import secrets
import time
from typing import Any, Optional

from backend.core.llm_logger import log_structured_event
from backend.engine.audio.audio_workflow import fill_audio_workflow
from backend.engine.audio.comfyui_audio import AudioResult, render_audio
from backend.engine.audio.lyria_audio import CLIP_SECONDS, lyria_prompt, render_lyria

LYRIA_PARALLEL_RENDERS = 2
SUNO_PARALLEL_RENDERS = 2
ELEVENLABS_PARALLEL_RENDERS = 2

_limits: dict[str, asyncio.Semaphore] = {}


def _limit(provider: str) -> asyncio.Semaphore:
    if provider not in _limits:
        concurrency = {
            "lyria": LYRIA_PARALLEL_RENDERS,
            "suno": SUNO_PARALLEL_RENDERS,
            "elevenlabs": ELEVENLABS_PARALLEL_RENDERS,
        }.get(provider, 1)
        _limits[provider] = asyncio.Semaphore(concurrency)
    return _limits[provider]


def track_duration(track: dict[str, Any], settings: dict[str, Any]) -> int:
    requested = track.get("duration") or settings["default_duration"]
    return max(5, min(int(requested), int(settings["max_duration"])))


async def _render_comfyui(track: dict[str, Any], settings: dict[str, Any]) -> AudioResult:
    workflow = settings.get("comfyui_workflow")
    if not workflow:
        raise ValueError("No ComfyUI audio workflow is uploaded.")
    graph = fill_audio_workflow(
        workflow,
        prompt=str(track.get("prompt") or ""),
        negative_prompt=str(track.get("negative_prompt") or ""),
        seed=int(track.get("seed") or secrets.randbelow(2**31)),
        duration=track_duration(track, settings),
    )
    return await render_audio(
        graph,
        comfyui_url=settings["comfyui_url"],
        timeout=int(settings["comfyui_timeout"]),
        output_node_id=str(settings.get("comfyui_output_node_id") or ""),
    )


def lyria_model_for(track: dict[str, Any], settings: dict[str, Any]) -> tuple[str, bool]:
    """(model, is_full_model): short loops use the 30-second clip model."""
    if track_duration(track, settings) <= CLIP_SECONDS:
        return settings["lyria_clip_model"], False
    return settings["lyria_full_model"], True


async def _render_lyria(
    track: dict[str, Any], settings: dict[str, Any], api_key: Optional[str]
) -> AudioResult:
    model, full = lyria_model_for(track, settings)
    prompt = lyria_prompt(
        str(track.get("prompt") or ""),
        str(track.get("negative_prompt") or ""),
        track_duration(track, settings),
        full,
    )
    return await render_lyria(
        prompt,
        model=model,
        api_key=api_key or "",
        timeout=int(settings["lyria_timeout"]),
        wav=bool(full and settings.get("lyria_wav")),
    )


async def _render_suno(
    track: dict[str, Any], settings: dict[str, Any], api_key: Optional[str]
) -> AudioResult:
    """Render with the connected Suno account; a refused token is refreshed and tried once more."""
    import uuid

    from backend.engine.audio.suno_audio import render_suno
    from backend.engine.audio.suno_oauth import SunoAuthError, get_valid_suno_token

    options: dict[str, Any] = {
        "suno_url": str(settings.get("suno_url") or ""),
        "timeout": int(settings.get("suno_timeout") or 300),
        "model": str(settings.get("suno_model") or ""),
        "duration": track.get("duration"),
        "negative_prompt": str(track.get("negative_prompt") or ""),
        "title": str(track.get("title") or "TaleWeaver Track"),
        "instrumental": bool(track.get("instrumental", True)),
        "spend_download_credits": bool(settings.get("suno_spend_download_credits")),
        # One key for both tries, so a retry never makes (and charges) a second song.
        "idempotency_key": str(uuid.uuid4()),
    }
    prompt = str(track.get("prompt") or "")
    token = await get_valid_suno_token(settings)
    try:
        return await render_suno(prompt, access_token=token, **options)
    except SunoAuthError:
        token = await get_valid_suno_token(settings, force_refresh=True)
        if not token:
            raise ValueError(
                "The Suno account connection expired. Connect it again in Admin > Audio."
            ) from None
        return await render_suno(prompt, access_token=token, **options)


def _track_seed(track: dict[str, Any]) -> Optional[int]:
    """The track's seed when it is a whole number, else None (ElevenLabs then picks one)."""
    seed = track.get("seed")
    if seed is None or isinstance(seed, bool):
        return None
    try:
        return int(seed)
    except (TypeError, ValueError):
        return None


async def _render_elevenlabs(
    track: dict[str, Any], settings: dict[str, Any], api_key: Optional[str]
) -> AudioResult:
    from backend.engine.audio.elevenlabs_music import render_elevenlabs_music

    return await render_elevenlabs_music(
        str(track.get("prompt") or ""),
        api_key=api_key or "",
        model=settings["elevenlabs_model"],
        duration_seconds=track_duration(track, settings),
        force_instrumental=bool(settings.get("elevenlabs_force_instrumental", True)),
        seed=_track_seed(track),
        timeout=int(settings["elevenlabs_timeout"]),
        output_format=settings["elevenlabs_output_format"],
    )


async def render_track(
    track: dict[str, Any], settings: dict[str, Any], api_key: Optional[str] = None
) -> tuple[bytes, str]:
    """Render one track with the configured provider; returns (audio bytes, extension)."""
    provider = settings.get("provider")
    if provider == "suno":
        result = await _render_suno(track, settings, api_key)
    elif provider == "lyria":
        result = await _render_lyria(track, settings, api_key)
    elif provider == "elevenlabs":
        result = await _render_elevenlabs(track, settings, api_key)
    else:
        result = await _render_comfyui(track, settings)
    return result.data, result.extension


async def render_exclusive(
    track: dict[str, Any], settings: dict[str, Any], api_key: Optional[str] = None
) -> tuple[bytes, str]:
    """``render_track`` within the provider's concurrency limit, with telemetry."""
    provider = str(settings.get("provider") or "comfyui")
    async with _limit(provider):
        started = time.monotonic()
        ok = False
        size = 0
        try:
            data, extension = await render_track(track, settings, api_key)
            ok, size = True, len(data)
            return data, extension
        finally:
            log_structured_event(
                "audio.render",
                provider=provider,
                seconds=round(time.monotonic() - started, 2),
                bytes=size,
                ok=ok,
            )
