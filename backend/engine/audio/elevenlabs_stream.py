"""ElevenLabs speech over the streaming endpoint.

``open_elevenlabs_stream`` checks the upstream status before the first byte is relayed, so errors
(rate limits, bad voice ids) still become proper HTTP errors instead of a broken audio stream.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from typing import Any, Final, Optional

import httpx

from backend.engine.audio.elevenlabs_voice_settings import request_voice_settings
from backend.engine.audio.tts_helpers import (
    TTSProviderError,
    TTSRateLimitError,
    TTSTimeoutError,
    _compute_429_retry_delay_seconds,
    _extract_error_detail,
)

logger = logging.getLogger(__name__)

ELEVENLABS_STREAM_URL: Final = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
OUTPUT_FORMAT: Final = "mp3_44100_128"
DEFAULT_MODEL: Final = "eleven_v4"
CONNECT_TIMEOUT_SECONDS: Final = 10.0
READ_TIMEOUT_SECONDS: Final = 60.0
FAST_MODEL_HINT: Final = "eleven_flash_v2_5"


def _timeout_error(
    exc: httpx.TimeoutException, model_id: str, text_len: int, started: float
) -> TTSTimeoutError:
    """A timeout that says whether ElevenLabs was unreachable or the model sent no audio.

    A connect timeout points at the server's network (DNS, IPv6 route, proxy, firewall); a read
    timeout means ElevenLabs accepted the request but the model produced no audio in time.
    """
    elapsed = time.monotonic() - started
    if isinstance(exc, (httpx.ConnectTimeout, httpx.PoolTimeout)):
        logger.warning(
            "ElevenLabs TTS connect timeout after %.1fs (%s, model=%s, chars=%d): the server "
            "could not open a connection to api.elevenlabs.io.",
            elapsed,
            type(exc).__name__,
            model_id,
            text_len,
        )
        return TTSTimeoutError(
            f"Could not connect to ElevenLabs within {CONNECT_TIMEOUT_SECONDS:.0f} seconds. "
            "Check the server's internet access to api.elevenlabs.io (DNS, IPv6, proxy, firewall)."
        )
    logger.warning(
        "ElevenLabs TTS read timeout after %.1fs (%s, model=%s, chars=%d): connected, but "
        "no audio arrived within %.0fs.",
        elapsed,
        type(exc).__name__,
        model_id,
        text_len,
        READ_TIMEOUT_SECONDS,
    )
    return TTSTimeoutError(
        f"ElevenLabs sent no audio within {READ_TIMEOUT_SECONDS:.0f} seconds "
        f"(model {model_id}). Retry, or choose a faster model such as {FAST_MODEL_HINT}."
    )


async def _relay(client: httpx.AsyncClient, response: httpx.Response) -> AsyncIterator[bytes]:
    try:
        async for chunk in response.aiter_bytes():
            if chunk:
                yield chunk
    finally:
        await response.aclose()
        await client.aclose()


async def _raise_for_status(response: httpx.Response) -> None:
    await response.aread()
    if response.status_code == 429:
        raise TTSRateLimitError(
            "ElevenLabs TTS rate limit reached.",
            retry_after_seconds=_compute_429_retry_delay_seconds(response, 1),
        )
    logger.error("ElevenLabs TTS error %s: %s", response.status_code, response.text)
    raise TTSProviderError(
        _extract_error_detail(
            response, f"ElevenLabs TTS request failed with status {response.status_code}"
        )
    )


async def open_elevenlabs_stream(
    text: str,
    voice_id: str,
    api_key: str,
    model_id: str = DEFAULT_MODEL,
    voice_settings: Optional[dict[str, Any]] = None,
) -> AsyncIterator[bytes]:
    """Starts streaming synthesis and returns the MP3 byte chunks as they arrive.

    ``voice_settings`` are the stored voice parameters; the defaults apply without them.
    """
    if not voice_id:
        raise TTSProviderError("No ElevenLabs voice selected.")
    model_id = model_id or DEFAULT_MODEL
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    )
    request = client.build_request(
        "POST",
        ELEVENLABS_STREAM_URL.format(voice_id=voice_id),
        params={"output_format": OUTPUT_FORMAT},
        headers={"Accept": "audio/mpeg", "xi-api-key": api_key},
        json={
            "text": text,
            "model_id": model_id,
            "voice_settings": request_voice_settings(voice_settings, model_id),
        },
    )
    started = time.monotonic()
    try:
        response = await client.send(request, stream=True)
    except httpx.TimeoutException as exc:
        await client.aclose()
        raise _timeout_error(exc, model_id, len(text), started) from exc
    except httpx.HTTPError as exc:
        await client.aclose()
        logger.warning("ElevenLabs TTS unreachable (%s: %s)", type(exc).__name__, exc)
        raise TTSProviderError(
            f"Could not reach ElevenLabs ({type(exc).__name__}). "
            "Check the server's internet access to api.elevenlabs.io."
        ) from exc

    if response.status_code != 200:
        try:
            await _raise_for_status(response)
        finally:
            await response.aclose()
            await client.aclose()
    return _relay(client, response)


async def synthesize_elevenlabs_bytes(
    text: str,
    voice_id: str,
    api_key: str,
    model_id: str = DEFAULT_MODEL,
    voice_settings: Optional[dict[str, Any]] = None,
) -> bytes:
    """The whole clip at once (downloads and fallback playback), over the same streaming endpoint."""
    started = time.monotonic()
    chunks = await open_elevenlabs_stream(text, voice_id, api_key, model_id, voice_settings)
    try:
        return b"".join([chunk async for chunk in chunks])
    except httpx.TimeoutException as exc:
        raise _timeout_error(exc, model_id or DEFAULT_MODEL, len(text), started) from exc
