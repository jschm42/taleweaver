"""Unit tests for Suno MCP audio provider integration and Suno Account OAuth."""

import base64
import time
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.core.audio_settings import (
    audio_api_key,
    is_audio_available,
    normalize_audio_settings,
    public_audio_settings,
)
from backend.core.security import encryption_util
from backend.engine.audio import audio_providers, suno_audio, suno_oauth
from backend.engine.audio.audio_test_runs import check_provider_ready
from backend.engine.audio.comfyui_audio import AudioResult


def test_suno_settings_normalization_and_public_view():
    enc_token = encryption_util.encrypt_key("secret-access-token")
    enc_refresh = encryption_util.encrypt_key("secret-refresh-token")
    raw = {
        "enabled": True,
        "provider": "suno",
        "suno_url": "https://api.suno.com/mcp",
        "suno_model": "v4",
        "suno_timeout": 240,
        "suno_client_id": "client-123",
        "suno_access_token_encrypted": enc_token,
        "suno_refresh_token_encrypted": enc_refresh,
        "suno_token_expires_at": time.time() + 3600,
    }
    normalized = normalize_audio_settings(raw)
    assert normalized["provider"] == "suno"
    assert normalized["suno_url"] == "https://api.suno.com/mcp"
    assert normalized["suno_model"] == "v4"
    assert normalized["suno_timeout"] == 240
    assert normalized["suno_client_id"] == "client-123"
    assert normalized["suno_access_token_encrypted"] == enc_token
    assert is_audio_available(normalized) is True

    public = public_audio_settings(normalized)
    assert "suno_access_token_encrypted" not in public
    assert "suno_refresh_token_encrypted" not in public
    assert public["is_suno_connected"] is True

    empty_public = public_audio_settings({"provider": "suno"})
    assert empty_public["is_suno_connected"] is False


def test_suno_audio_api_key_resolution():
    settings = {"provider": "suno"}
    assert audio_api_key(None, settings) is None


def test_suno_check_provider_ready():
    # Not connected raises ValueError
    with pytest.raises(ValueError, match="Suno MCP requires connecting your Suno account"):
        check_provider_ready({"provider": "suno"}, None)

    # Valid when OAuth token encrypted exists
    enc = encryption_util.encrypt_key("token")
    check_provider_ready({"provider": "suno", "suno_access_token_encrypted": enc}, None)
    # Valid with passed api_key (e.g. override)
    check_provider_ready({"provider": "suno"}, "direct-bearer-token")


def test_suno_oauth_url_and_state_validation():
    redirect_uri = "http://localhost:5173/api/settings/audio/suno/oauth/callback"
    client_id = "test-client-id"
    auth_url, state = suno_oauth.build_suno_authorize_url(redirect_uri, client_id)

    assert "https://studio-api-prod.suno.com/api/v2/external/oauth/authorize/" in auth_url
    assert f"client_id={client_id}" in auth_url
    assert "code_challenge=" in auth_url
    assert "code_challenge_method=S256" in auth_url

    decoded = suno_oauth.decode_suno_state(state)
    assert decoded["client_id"] == client_id
    assert decoded["redirect_uri"] == redirect_uri
    assert "verifier" in decoded


@pytest.mark.asyncio
async def test_suno_dynamic_client_registration():
    async def mock_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == suno_oauth.SUNO_REGISTRATION_ENDPOINT
        return httpx.Response(
            201, json={"client_id": "dcr-mocked-123", "client_name": "TaleWeaver"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as client:
        client_id = await suno_oauth.register_suno_client(client, "http://localhost/callback")
        assert client_id == "dcr-mocked-123"


@pytest.mark.asyncio
async def test_suno_code_exchange_and_token_refresh():
    async def mock_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == suno_oauth.SUNO_TOKEN_ENDPOINT
        body = request.content.decode("utf-8")
        if "grant_type=authorization_code" in body:
            return httpx.Response(
                200,
                json={
                    "access_token": "mock-access-token",
                    "refresh_token": "mock-refresh-token",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )
        if "grant_type=refresh_token" in body:
            return httpx.Response(
                200,
                json={
                    "access_token": "new-access-token",
                    "refresh_token": "new-refresh-token",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )
        return httpx.Response(400, text="Bad Request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as client:
        tokens = await suno_oauth.exchange_suno_code(
            client,
            code="auth-code-123",
            verifier="code-verifier-456",
            redirect_uri="http://localhost/callback",
            client_id="client-xyz",
        )
        assert tokens["access_token"] == "mock-access-token"
        assert tokens["refresh_token"] == "mock-refresh-token"

        refreshed = await suno_oauth.refresh_suno_token(
            client,
            refresh_token="mock-refresh-token",
            client_id="client-xyz",
        )
        assert refreshed["access_token"] == "new-access-token"


@pytest.mark.asyncio
async def test_get_valid_suno_token(monkeypatch):
    # Valid existing unexpired token
    valid_access = "my-active-token"
    settings = {
        "suno_access_token_encrypted": encryption_util.encrypt_key(valid_access),
        "suno_token_expires_at": time.time() + 1000,
        "suno_client_id": "client-id",
    }
    token = await suno_oauth.get_valid_suno_token(settings)
    assert token == valid_access

    # Expired token with refresh token triggers refresh
    expired_settings = {
        "suno_access_token_encrypted": encryption_util.encrypt_key("old-token"),
        "suno_refresh_token_encrypted": encryption_util.encrypt_key("valid-refresh"),
        "suno_token_expires_at": time.time() - 10,
        "suno_client_id": "client-id",
    }

    async def mock_refresh(client, refresh_token, client_id):
        return {"access_token": "auto-refreshed-token", "expires_in": 3600}

    monkeypatch.setattr(suno_oauth, "refresh_suno_token", mock_refresh)
    refreshed_token = await suno_oauth.get_valid_suno_token(expired_settings)
    assert refreshed_token == "auto-refreshed-token"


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
        "suno_access_token_encrypted": encryption_util.encrypt_key("oauth-token-abc"),
        "suno_token_expires_at": time.time() + 1000,
        "suno_timeout": 120,
        "suno_model": "v4",
    }
    data, ext = await audio_providers.render_track(
        {"prompt": "forest ambient", "duration": 45},
        settings,
    )

    assert data == b"provider-test-audio"
    assert ext == "mp3"
    mock_render.assert_called_once()
    assert mock_render.call_args.kwargs["api_key"] == "oauth-token-abc"
    assert mock_render.call_args.kwargs["prompt"] == "forest ambient"


@pytest.mark.asyncio
async def test_suno_oauth_api_endpoints(auth_client, setup_test_db, monkeypatch):
    import urllib.parse

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if url_str == suno_oauth.SUNO_REGISTRATION_ENDPOINT:
            return httpx.Response(201, json={"client_id": "api-client-123"})
        if url_str == suno_oauth.SUNO_TOKEN_ENDPOINT:
            return httpx.Response(
                200,
                json={
                    "access_token": "bearer-token-live",
                    "refresh_token": "refresh-token-live",
                    "expires_in": 3600,
                },
            )
        return httpx.Response(400, text="Bad Request")

    orig_client = httpx.AsyncClient
    transport = httpx.MockTransport(mock_handler)
    monkeypatch.setattr(
        "backend.api.routes.audio_settings_api.httpx.AsyncClient",
        lambda *args, **kwargs: orig_client(transport=transport),
    )

    # 1. Start OAuth
    res_start = await auth_client.get("/api/settings/audio/suno/oauth/start")
    assert res_start.status_code == 200
    auth_url = res_start.json()["url"]
    assert "https://studio-api-prod.suno.com/api/v2/external/oauth/authorize/" in auth_url

    parsed = urllib.parse.urlparse(auth_url)
    qs = urllib.parse.parse_qs(parsed.query)
    state = qs["state"][0]

    # 2. Callback
    res_cb = await auth_client.get(
        f"/api/settings/audio/suno/oauth/callback?code=mock-code&state={state}",
        follow_redirects=False,
    )
    assert res_cb.status_code == 302
    assert "/admin?section=audio&suno=connected" in res_cb.headers["location"]

    # Check settings now report connected
    res_settings = await auth_client.get("/api/settings/audio")
    assert res_settings.status_code == 200
    assert res_settings.json()["is_suno_connected"] is True

    # 3. Disconnect
    res_disc = await auth_client.post("/api/settings/audio/suno/oauth/disconnect")
    assert res_disc.status_code == 200
    assert res_disc.json()["is_suno_connected"] is False
