"""Tests for ElevenLabs streaming speech (two-step token flow and upstream relay)."""

import os
import subprocess
import sys
import time

import httpx
import pytest
from httpx import AsyncClient

from backend.core.config import settings
from backend.engine.audio import elevenlabs_stream, stream_tokens
from backend.engine.audio.tts_helpers import TTSProviderError, TTSRateLimitError, TTSTimeoutError
from tests.test_tts_api import _enable_tts_for_test_user

VOICE = "N" * 20


def _mock_elevenlabs(monkeypatch, handler):
    """Routes the stream client's requests to ``handler`` instead of ElevenLabs."""
    real_client = httpx.AsyncClient
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(
        elevenlabs_stream.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(recording), **kwargs),
    )
    return seen


@pytest.mark.asyncio
async def test_open_stream_relays_audio_chunks(monkeypatch):
    # Arrange
    seen = _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(200, content=b"ID3audio"))

    # Act
    chunks = await elevenlabs_stream.open_elevenlabs_stream(
        "[sighs] Hi.", VOICE, "key", "eleven_v4"
    )
    audio = b"".join([chunk async for chunk in chunks])

    # Assert
    assert audio == b"ID3audio"
    assert seen[0].url.path == f"/v1/text-to-speech/{VOICE}/stream"
    assert seen[0].url.params["output_format"] == "mp3_44100_128"
    assert seen[0].headers["xi-api-key"] == "key"


@pytest.mark.asyncio
async def test_open_stream_raises_before_relaying_on_rate_limit(monkeypatch):
    # Arrange
    _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(429, headers={"Retry-After": "3"}))

    # Act / Assert
    with pytest.raises(TTSRateLimitError):
        await elevenlabs_stream.open_elevenlabs_stream("Hi.", VOICE, "key")


@pytest.mark.asyncio
async def test_open_stream_reports_provider_errors(monkeypatch):
    # Arrange
    _mock_elevenlabs(
        monkeypatch,
        lambda _r: httpx.Response(400, json={"detail": {"message": "voice_not_found"}}),
    )

    # Act / Assert
    with pytest.raises(TTSProviderError, match="voice_not_found"):
        await elevenlabs_stream.open_elevenlabs_stream("Hi.", VOICE, "key")


def _raise(exc: Exception):
    def handler(_request: httpx.Request) -> httpx.Response:
        raise exc

    return handler


class _StalledBody(httpx.AsyncByteStream):
    """A body that starts, then times out like an upstream that stops sending audio."""

    async def __aiter__(self):
        yield b"ID3"
        raise httpx.ReadTimeout("stalled")


@pytest.mark.asyncio
async def test_connect_timeout_points_at_the_server_network(monkeypatch, caplog):
    # Arrange
    _mock_elevenlabs(monkeypatch, _raise(httpx.ConnectTimeout("connect")))

    # Act / Assert
    with pytest.raises(TTSTimeoutError, match="Could not connect to ElevenLabs"):
        await elevenlabs_stream.open_elevenlabs_stream("Hi.", VOICE, "key", "eleven_v4")
    assert "connect timeout" in caplog.text
    assert "model=eleven_v4" in caplog.text


@pytest.mark.asyncio
async def test_read_timeout_names_the_model_and_a_faster_one(monkeypatch, caplog):
    # Arrange
    _mock_elevenlabs(monkeypatch, _raise(httpx.ReadTimeout("read")))

    # Act / Assert
    with pytest.raises(TTSTimeoutError, match=r"no audio .*model eleven_v3.*eleven_flash_v2_5"):
        await elevenlabs_stream.open_elevenlabs_stream("Hi.", VOICE, "key", "eleven_v3")
    assert "read timeout" in caplog.text


@pytest.mark.asyncio
async def test_whole_clip_reports_a_stalled_body_as_read_timeout(monkeypatch):
    # Arrange
    _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(200, stream=_StalledBody()))

    # Act / Assert
    with pytest.raises(TTSTimeoutError, match="sent no audio"):
        await elevenlabs_stream.synthesize_elevenlabs_bytes("Hi.", VOICE, "key", "eleven_v4")


@pytest.mark.asyncio
async def test_connection_errors_name_the_error_type(monkeypatch):
    # Arrange
    _mock_elevenlabs(monkeypatch, _raise(httpx.ConnectError("refused")))

    # Act / Assert
    with pytest.raises(TTSProviderError, match="ConnectError"):
        await elevenlabs_stream.open_elevenlabs_stream("Hi.", VOICE, "key")


@pytest.mark.asyncio
async def test_stream_token_flow_relays_audio_once(auth_client: AsyncClient, monkeypatch):
    # Arrange
    await _enable_tts_for_test_user(
        provider="elevenlabs", elevenlabs_voice_id=VOICE, selected_model="eleven_v4"
    )
    seen = _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(200, content=b"mp3-bytes"))

    # Act
    prepared = await auth_client.post(
        "/api/tts/stream", json={"text": "<sigh> Hello there.", "voice_override": "M" * 20}
    )
    token = prepared.json()["token"]
    first = await auth_client.get(f"/api/tts/stream/{token}")
    second = await auth_client.get(f"/api/tts/stream/{token}")

    # Assert
    assert prepared.status_code == 200
    assert first.status_code == 200
    assert first.headers["content-type"] == "audio/mpeg"
    assert first.content == b"mp3-bytes"
    assert second.status_code == 404
    body = seen[0].read().decode()
    assert "[sighs] Hello there." in body
    assert seen[0].url.path.endswith(f"/{'M' * 20}/stream")


@pytest.mark.asyncio
async def test_stream_is_refused_for_gemini(auth_client: AsyncClient):
    # Arrange
    await _enable_tts_for_test_user()

    # Act
    resp = await auth_client.post("/api/tts/stream", json={"text": "Hello."})

    # Assert
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_unknown_stream_token_is_rejected(auth_client: AsyncClient):
    # Arrange / Act
    resp = await auth_client.get("/api/tts/stream/not-a-token")

    # Assert
    assert resp.status_code == 404


PENDING = stream_tokens.PendingStream("Hi.", VOICE, "eleven_v4", "secret-key")


@pytest.fixture
def stream_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path / stream_tokens.STREAM_DIR


def test_stream_token_works_in_another_worker_process(stream_dir):
    # Arrange
    token = stream_tokens.store_pending_stream(PENDING)
    script = (
        "import sys; from backend.engine.audio.stream_tokens import take_pending_stream; "
        "print('voice=' + take_pending_stream(sys.argv[1]).voice_id)"
    )
    env = {
        **os.environ,
        "DATA_DIR": str(stream_dir.parent),
        "ENCRYPTION_KEY": str(settings.ENCRYPTION_KEY),
    }

    # Act
    other = subprocess.run(  # noqa: S603 - fixed command, own interpreter
        [sys.executable, "-c", script, token], env=env, capture_output=True, text=True, check=True
    )

    # Assert
    assert f"voice={VOICE}" in other.stdout
    assert stream_tokens.take_pending_stream(token) is None


def test_stored_stream_hides_token_and_key(stream_dir):
    # Arrange / Act
    token = stream_tokens.store_pending_stream(PENDING)

    # Assert
    [file] = stream_dir.iterdir()
    assert token not in file.name
    assert "secret-key" not in file.read_text()
    assert file.stat().st_mode & 0o077 == 0


def test_expired_streams_are_refused_and_removed(stream_dir, monkeypatch):
    # Arrange
    token = stream_tokens.store_pending_stream(PENDING)
    stream_tokens.store_pending_stream(PENDING)
    later = time.time() + stream_tokens.TOKEN_TTL_SECONDS + 1
    monkeypatch.setattr(stream_tokens.time, "time", lambda: later)

    # Act / Assert
    assert stream_tokens.take_pending_stream(token) is None
    stream_tokens._drop_expired(str(stream_dir))
    assert list(stream_dir.iterdir()) == []
