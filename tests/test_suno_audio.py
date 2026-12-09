"""Unit tests for Suno MCP audio provider integration."""

import base64
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.core.audio_settings import (
    audio_api_key,
    is_audio_available,
    normalize_audio_settings,
    public_audio_settings,
)
from backend.engine.audio import audio_providers, suno_audio
from backend.engine.audio.audio_test_runs import check_provider_ready
from backend.engine.audio.comfyui_audio import AudioResult


def test_suno_settings_normalization_and_public_view():
    raw = {
        "enabled": True,
        "provider": "suno",
        "suno_url": "https://api.suno.com/mcp",
        "suno_model": "v4",
        "suno_timeout": 240,
        "suno_api_key": "secret-suno-token",
    }
    normalized = normalize_audio_settings(raw)
    assert normalized["provider"] == "suno"
    assert normalized["suno_url"] == "https://api.suno.com/mcp"
    assert normalized["suno_model"] == "v4"
    assert normalized["suno_timeout"] == 240
    assert normalized["suno_api_key"] == "secret-suno-token"
    assert is_audio_available(normalized) is True

    public = public_audio_settings(normalized)
    assert "suno_api_key" not in public
    assert public["has_suno_api_key"] is True


def test_suno_audio_api_key_resolution():
    settings = {"provider": "suno", "suno_api_key": "my-custom-key"}
    assert audio_api_key(None, settings) == "my-custom-key"

    empty_settings = {"provider": "suno", "suno_api_key": ""}
    assert audio_api_key(None, empty_settings) is None


def test_suno_check_provider_ready():
    # Missing key raises ValueError
    with pytest.raises(ValueError, match="Suno MCP needs an API key"):
        check_provider_ready({"provider": "suno", "suno_api_key": ""}, None)

    # Valid with setting key
    check_provider_ready({"provider": "suno", "suno_api_key": "key123"}, None)
    # Valid with passed api_key
    check_provider_ready({"provider": "suno", "suno_api_key": ""}, "key123")


@pytest.mark.asyncio
async def test_suno_render_official_workflow(monkeypatch):
    test_audio_bytes = b"fake-suno-mp3-content"

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if url_str == "https://cdn.suno.com/track.mp3":
            return httpx.Response(
                200, content=test_audio_bytes, headers={"content-type": "audio/mpeg"}
            )

        assert request.headers.get("authorization") == "Bearer test-token"
        body = request.content.decode("utf-8")
        import json

        data = json.loads(body)
        method = data.get("method")
        params = data.get("params", {})

        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "tools": [
                            {"name": "audio-create"},
                            {"name": "audio-wait"},
                            {"name": "audio-download"},
                        ]
                    },
                },
            )
        if method == "tools/call":
            tool_name = params.get("name")
            if tool_name == "audio-create":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {"id": "clip_abc123", "status": "submitted"}
                        },
                    },
                )
            if tool_name == "audio-wait":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {"status": "complete"},
                    },
                )
            if tool_name == "audio-download":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "status": "ok",
                                "url": "https://cdn.suno.com/track.mp3",
                            }
                        },
                    },
                )
        return httpx.Response(400, text="Bad Request")

    orig_client = httpx.AsyncClient
    transport = httpx.MockTransport(mock_handler)
    monkeypatch.setattr(
        suno_audio.httpx,
        "AsyncClient",
        lambda *args, **kwargs: orig_client(transport=transport),
    )

    result = await suno_audio.render_suno(
        prompt="dark ambient fantasy tavern",
        suno_url="https://api.suno.com/mcp",
        api_key="test-token",
        timeout=60,
        model="v4",
    )
    assert isinstance(result, AudioResult)
    assert result.data == test_audio_bytes
    assert result.extension == "mp3"


@pytest.mark.asyncio
async def test_suno_render_inline_audio_response(monkeypatch):
    test_audio = b"inline-audio-data"
    b64_audio = base64.b64encode(test_audio).decode("ascii")

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode("utf-8"))
        if body.get("method") == "tools/list":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "generate_music"}]}},
            )
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "content": [{"type": "audio", "data": b64_audio, "mimeType": "audio/mp3"}]
                },
            },
        )

    orig_client = httpx.AsyncClient
    transport = httpx.MockTransport(mock_handler)
    monkeypatch.setattr(
        suno_audio.httpx,
        "AsyncClient",
        lambda *args, **kwargs: orig_client(transport=transport),
    )

    result = await suno_audio.render_suno(
        prompt="celtic lute ballad",
        suno_url="https://api.suno.com/mcp",
        api_key="token-xyz",
    )
    assert result.data == test_audio
    assert result.extension == "mp3"


@pytest.mark.asyncio
async def test_suno_render_via_audio_providers(monkeypatch):
    expected_result = AudioResult(data=b"provider-test-audio", extension="mp3")
    mock_render = AsyncMock(return_value=expected_result)
    monkeypatch.setattr(suno_audio, "render_suno", mock_render)

    settings = {
        "provider": "suno",
        "suno_url": "https://api.suno.com/mcp",
        "suno_api_key": "provider-key",
        "suno_timeout": 120,
        "suno_model": "v4",
    }
    data, ext = await audio_providers.render_track(
        {"prompt": "forest ambient", "duration": 45},
        settings,
        api_key="override-key",
    )

    assert data == b"provider-test-audio"
    assert ext == "mp3"
    mock_render.assert_called_once()
    assert mock_render.call_args.kwargs["api_key"] == "override-key"
    assert mock_render.call_args.kwargs["prompt"] == "forest ambient"
