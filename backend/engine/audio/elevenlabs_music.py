"""ElevenLabs music transport (``POST /v1/music``).

The request names the prompt, the track length in milliseconds (10 s to 5 min), the model and
whether vocals are blocked; ``output_format`` is a query parameter. The reply streams the audio
file itself, so the download is capped at ``MAX_AUDIO_BYTES``. The key is the ElevenLabs key the
TTS engine uses too.
"""

from __future__ import annotations

from typing import Any, Optional

import httpx

from backend.engine.audio.comfyui_audio import MAX_AUDIO_BYTES, AudioResult
from backend.engine.audio.tts_helpers import _extract_error_detail

MUSIC_URL = "https://api.elevenlabs.io/v1/music"
DEFAULT_MODEL = "music_v1"
MIN_LENGTH_MS = 10_000
MAX_LENGTH_MS = 300_000
CONNECT_TIMEOUT_SECONDS = 10.0

_STATUS_MESSAGES = {
    401: "ElevenLabs rejected the API key. Check the key in the Provider Vault.",
    403: (
        "ElevenLabs refused the request for this plan (music generation may not be included). "
        "Check your ElevenLabs plan."
    ),
    429: "ElevenLabs rate limit reached. Retry in a moment.",
}


def music_length_ms(duration_seconds: Optional[int]) -> int:
    """Track length for the request, clamped to what ElevenLabs accepts."""
    requested = int(duration_seconds or 30) * 1000
    return max(MIN_LENGTH_MS, min(requested, MAX_LENGTH_MS))


def _bad_prompt_message(response: httpx.Response) -> Optional[str]:
    """The suggestion of a ``bad_prompt`` rejection, or None for other errors."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return None
    if not isinstance(detail, dict) or detail.get("status") != "bad_prompt":
        return None
    data = detail.get("data") if isinstance(detail.get("data"), dict) else {}
    hint = data.get("prompt_suggestion") or detail.get("message") or "no details"
    return f"ElevenLabs rejected the prompt as unsafe or unusable: {hint}"


def _error_message(response: httpx.Response) -> str:
    status = response.status_code
    if status in _STATUS_MESSAGES:
        return _STATUS_MESSAGES[status]
    if status in (400, 422):
        bad_prompt = _bad_prompt_message(response)
        if bad_prompt:
            return bad_prompt
    detail = _extract_error_detail(response, f"HTTP {status}")
    return f"ElevenLabs music request failed with status {status}: {detail}"


async def _read_capped(response: httpx.Response) -> bytes:
    data = bytearray()
    async for chunk in response.aiter_bytes():
        if len(data) + len(chunk) > MAX_AUDIO_BYTES:
            raise ValueError("ElevenLabs audio exceeds the 96 MiB download limit.")
        data.extend(chunk)
    return bytes(data)


async def _post_music(
    body: dict[str, Any], *, api_key: str, timeout: int, output_format: str
) -> bytes:
    headers = {"xi-api-key": api_key, "Accept": "audio/mpeg", "Content-Type": "application/json"}
    client_timeout = httpx.Timeout(timeout, connect=CONNECT_TIMEOUT_SECONDS)
    async with (
        httpx.AsyncClient(timeout=client_timeout, follow_redirects=False) as client,
        client.stream(
            "POST",
            MUSIC_URL,
            json=body,
            headers=headers,
            params={"output_format": output_format},
        ) as response,
    ):
        if response.is_error:
            await response.aread()
            raise ValueError(_error_message(response))
        return await _read_capped(response)


async def render_elevenlabs_music(
    prompt: str,
    *,
    api_key: str,
    model: str = DEFAULT_MODEL,
    duration_seconds: Optional[int] = None,
    force_instrumental: bool = True,
    seed: Optional[int] = None,
    timeout: int = 300,
    output_format: str = "mp3_44100_128",
) -> AudioResult:
    """Render one track with ElevenLabs music and return the MP3 file."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("ElevenLabs needs a music prompt.")
    if not api_key:
        raise ValueError("ElevenLabs needs an ElevenLabs API key.")
    body: dict[str, Any] = {
        "prompt": prompt,
        "music_length_ms": music_length_ms(duration_seconds),
        "model_id": model,
        "force_instrumental": bool(force_instrumental),
    }
    if seed is not None:
        body["seed"] = int(seed)
    try:
        data = await _post_music(
            body, api_key=api_key, timeout=timeout, output_format=output_format
        )
    except (httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
        raise ValueError(
            "Could not connect to ElevenLabs within 10 seconds. Check the server's internet "
            "access to api.elevenlabs.io (DNS, IPv6, proxy, firewall)."
        ) from exc
    except httpx.TimeoutException as exc:
        raise ValueError(
            f"ElevenLabs sent no audio within {timeout} seconds (model {model}). "
            "Retry, or shorten the track."
        ) from exc
    except httpx.HTTPError as exc:
        raise ValueError(
            f"Could not reach ElevenLabs ({type(exc).__name__}). Check the server's internet "
            "access to api.elevenlabs.io."
        ) from exc
    if not data:
        raise ValueError("ElevenLabs returned no audio.")
    return AudioResult(data, "mp3")
