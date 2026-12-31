"""Streaming speech for ElevenLabs: audio plays while it is still being generated.

An ``<audio>`` element cannot send the auth header, so playback takes two steps:
``POST /tts/stream`` (authenticated) checks the settings and parks the request under a random,
single-use token (``stream_tokens``, valid in every worker); ``GET /tts/stream/{token}`` relays the
ElevenLabs audio stream for that token.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.tts_api import (
    _rate_limit_http_exception,
    _resolve_elevenlabs_voice,
    _resolve_tts_config,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.audio.elevenlabs_stream import open_elevenlabs_stream
from backend.engine.audio.elevenlabs_voices import looks_like_voice_id
from backend.engine.audio.stream_tokens import (
    PendingStream,
    store_pending_stream,
    take_pending_stream,
)
from backend.engine.audio.tts_helpers import TTSProviderError, TTSRateLimitError, TTSTimeoutError
from backend.engine.audio.tts_slots import slot_name
from backend.engine.audio.tts_tag_format import prepare_elevenlabs_text
from backend.engine.audio.voice_casting import NPC_VOICE_PROVIDER
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tts", tags=["TTS"])


class TTSStreamPayload(BaseModel):
    text: str = Field(default="", max_length=5000)
    voice_override: Optional[str] = Field(default=None, max_length=100)
    # Speech slot: "narration" (Game Master) or "dialogue" (spoken character lines).
    slot: Optional[str] = Field(default=None, max_length=20)


@router.post("/stream")
async def prepare_tts_stream(
    payload: TTSStreamPayload = Body(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns a single-use token for streaming this text; only used with ElevenLabs."""
    slot = slot_name(payload.slot)
    config = await _resolve_tts_config(db, current_user, require_enabled=True, slot=slot)
    if config.provider != NPC_VOICE_PROVIDER:
        raise HTTPException(
            status_code=409, detail="Streaming playback is used with ElevenLabs only."
        )
    text = prepare_elevenlabs_text(payload.text, config.model, config.use_vocal_tags)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Text is required for TTS generation.")

    voice_id = _resolve_elevenlabs_voice(config, payload.voice_override)
    # Shows in the server log which voice each line was sent with ("voices keep switching").
    logger.info(
        "[TTS] Stream: slot=%s, model=%s, voice=%s, character_voice=%s",
        slot,
        config.model,
        voice_id,
        looks_like_voice_id(payload.voice_override),
    )
    pending = PendingStream(
        text=text,
        voice_id=voice_id,
        model_id=config.model,
        api_key=str(config.api_key),
        voice_settings=config.elevenlabs_voice_settings,
    )
    token = await asyncio.to_thread(store_pending_stream, pending)
    return {"token": token}


@router.get("/stream/{token}")
async def stream_tts(token: str):
    """Relays the audio for a prepared token (no auth header: the token is the credential)."""
    pending = await asyncio.to_thread(take_pending_stream, token)
    if not pending:
        raise HTTPException(status_code=404, detail="Unknown or expired speech stream.")
    try:
        chunks = await open_elevenlabs_stream(
            pending.text,
            pending.voice_id,
            pending.api_key,
            pending.model_id,
            pending.voice_settings,
        )
    except TTSRateLimitError as exc:
        raise _rate_limit_http_exception(exc) from exc
    except TTSTimeoutError as exc:
        raise HTTPException(status_code=504, detail=f"TTS generation timed out. {exc}") from exc
    except TTSProviderError as exc:
        raise HTTPException(status_code=502, detail=f"TTS Provider error: {exc}") from exc
    return StreamingResponse(chunks, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
