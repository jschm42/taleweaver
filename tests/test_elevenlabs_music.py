"""ElevenLabs music provider (all HTTP mocked)."""

import json
from types import SimpleNamespace

import httpx
import pytest

from backend.core import api_keys
from backend.core.audio_settings import (
    audio_api_key,
    is_audio_available,
    normalize_audio_settings,
    public_audio_settings,
)
from backend.core.security import encryption_util
from backend.engine.audio import audio_providers, elevenlabs_music
from backend.engine.audio.audio_test_runs import check_provider_ready
from backend.engine.audio.comfyui_audio import AudioResult

MUSIC_URL = "https://api.elevenlabs.io/v1/music"
REAL_ASYNC_CLIENT = httpx.AsyncClient


def _patch_httpx(monkeypatch, module, handler):
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        module.httpx, "AsyncClient", lambda *args, **kwargs: REAL_ASYNC_CLIENT(transport=transport)
    )


class Recorder:
    """Answers every request with ``response`` and keeps the requests."""

    def __init__(self, response: httpx.Response):
        self.response = response
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.response

    @property
    def body(self) -> dict:
        return json.loads(self.requests[-1].content)


def _ok(content: bytes = b"mp3-bytes") -> httpx.Response:
    return httpx.Response(200, content=content, headers={"content-type": "audio/mpeg"})


async def test_render_posts_prompt_length_and_format(monkeypatch):
    # Arrange
    recorder = Recorder(_ok())
    _patch_httpx(monkeypatch, elevenlabs_music, recorder)

    # Act
    result = await elevenlabs_music.render_elevenlabs_music(
        "  dark ambient drones  ",
        api_key="el-key",
        duration_seconds=45,
        output_format="mp3_44100_192",
    )

    # Assert
    request = recorder.requests[0]
    assert result == AudioResult(b"mp3-bytes", "mp3")
    assert request.method == "POST"
    assert str(request.url.copy_with(query=None)) == MUSIC_URL
    assert request.url.params["output_format"] == "mp3_44100_192"
    assert request.headers["xi-api-key"] == "el-key"
    assert recorder.body == {
        "prompt": "dark ambient drones",
        "music_length_ms": 45_000,
        "model_id": "music_v1",
        "force_instrumental": True,
    }


async def test_seed_is_sent_only_when_given(monkeypatch):
    # Arrange
    recorder = Recorder(_ok())
    _patch_httpx(monkeypatch, elevenlabs_music, recorder)

    # Act
    await elevenlabs_music.render_elevenlabs_music("rain", api_key="k", seed=42)

    # Assert
    assert recorder.body["seed"] == 42


@pytest.mark.parametrize(("seconds", "expected"), [(3, 10_000), (None, 30_000), (900, 300_000)])
async def test_length_is_clamped(monkeypatch, seconds, expected):
    # Arrange
    recorder = Recorder(_ok())
    _patch_httpx(monkeypatch, elevenlabs_music, recorder)

    # Act
    await elevenlabs_music.render_elevenlabs_music("rain", api_key="k", duration_seconds=seconds)

    # Assert
    assert recorder.body["music_length_ms"] == expected


@pytest.mark.parametrize(
    ("prompt", "key", "message"),
    [("   ", "k", "music prompt"), ("rain", "", "API key")],
)
async def test_missing_prompt_or_key_is_rejected(prompt, key, message):
    with pytest.raises(ValueError, match=message):
        await elevenlabs_music.render_elevenlabs_music(prompt, api_key=key)


async def test_bad_prompt_surfaces_the_suggestion(monkeypatch):
    # Arrange
    detail = {
        "status": "bad_prompt",
        "message": "Prompt names an artist.",
        "data": {"prompt_suggestion": "moody synthwave without artist names"},
    }
    _patch_httpx(
        monkeypatch, elevenlabs_music, Recorder(httpx.Response(400, json={"detail": detail}))
    )

    # Act / Assert
    with pytest.raises(ValueError, match="moody synthwave without artist names"):
        await elevenlabs_music.render_elevenlabs_music("in the style of X", api_key="k")


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "Provider Vault"), (403, "plan"), (429, "rate limit"), (500, "status 500: boom")],
)
async def test_error_statuses_are_actionable(monkeypatch, status, message):
    # Arrange
    response = httpx.Response(status, json={"detail": {"message": "boom"}})
    _patch_httpx(monkeypatch, elevenlabs_music, Recorder(response))

    # Act / Assert
    with pytest.raises(ValueError, match=message) as info:
        await elevenlabs_music.render_elevenlabs_music("rain", api_key="secret-key")
    assert "secret-key" not in str(info.value)


async def test_oversized_download_aborts(monkeypatch):
    # Arrange
    monkeypatch.setattr(elevenlabs_music, "MAX_AUDIO_BYTES", 4)
    _patch_httpx(monkeypatch, elevenlabs_music, Recorder(_ok(b"0123456789")))

    # Act / Assert
    with pytest.raises(ValueError, match="96 MiB"):
        await elevenlabs_music.render_elevenlabs_music("rain", api_key="k")


async def test_empty_audio_is_an_error(monkeypatch):
    _patch_httpx(monkeypatch, elevenlabs_music, Recorder(_ok(b"")))
    with pytest.raises(ValueError, match="no audio"):
        await elevenlabs_music.render_elevenlabs_music("rain", api_key="k")


async def test_connect_timeout_has_a_network_hint(monkeypatch):
    def handler(request):
        raise httpx.ConnectTimeout("slow", request=request)

    _patch_httpx(monkeypatch, elevenlabs_music, handler)
    with pytest.raises(ValueError, match="within 10 seconds"):
        await elevenlabs_music.render_elevenlabs_music("rain", api_key="k")


async def test_render_exclusive_dispatches_to_elevenlabs(monkeypatch):
    # Arrange
    calls: list[dict] = []
    events: list[tuple[str, dict]] = []

    async def fake_render(prompt, **kwargs):
        calls.append({"prompt": prompt, **kwargs})
        return AudioResult(b"mp3", "mp3")

    monkeypatch.setattr(elevenlabs_music, "render_elevenlabs_music", fake_render)
    monkeypatch.setattr(
        audio_providers, "log_structured_event", lambda name, **kw: events.append((name, kw))
    )
    settings = normalize_audio_settings({"enabled": True, "provider": "elevenlabs"})
    track = {"prompt": "tavern lute", "duration": 60, "seed": "7"}

    # Act
    data, extension = await audio_providers.render_exclusive(track, settings, "el-key")

    # Assert
    assert (data, extension) == (b"mp3", "mp3")
    assert calls == [
        {
            "prompt": "tavern lute",
            "api_key": "el-key",
            "model": "music_v1",
            "duration_seconds": 60,
            "force_instrumental": True,
            "seed": 7,
            "timeout": 300,
            "output_format": "mp3_44100_128",
        }
    ]
    assert events[0][0] == "audio.render"
    assert events[0][1]["provider"] == "elevenlabs"
    assert events[0][1]["ok"] is True


def test_settings_defaults_and_public_view():
    # Act
    settings = normalize_audio_settings({"provider": "elevenlabs"})
    public = public_audio_settings({"provider": "elevenlabs"})

    # Assert
    for view in (settings, public):
        assert view["provider"] == "elevenlabs"
        assert view["elevenlabs_model"] == "music_v1"
        assert view["elevenlabs_timeout"] == 300
        assert view["elevenlabs_force_instrumental"] is True
        assert view["elevenlabs_output_format"] == "mp3_44100_128"
    assert is_audio_available({"enabled": True, "provider": "elevenlabs"})


def test_audio_api_key_uses_the_elevenlabs_key(monkeypatch):
    # Arrange
    monkeypatch.setattr(api_keys, "settings", SimpleNamespace(get_env_api_key=lambda p: None))
    keys = {
        "elevenlabs": encryption_util.encrypt_key("el-key"),
        "google": encryption_util.encrypt_key("g-key"),
    }
    user = SimpleNamespace(encrypted_api_keys=keys)

    # Act / Assert
    assert audio_api_key(user, {"provider": "elevenlabs"}) == "el-key"
    assert audio_api_key(user, {"provider": "lyria"}) == "g-key"


def test_check_provider_ready_needs_a_key():
    settings = normalize_audio_settings({"provider": "elevenlabs"})
    with pytest.raises(ValueError, match="ElevenLabs API key"):
        check_provider_ready(settings, None)
    check_provider_ready(settings, "el-key")
