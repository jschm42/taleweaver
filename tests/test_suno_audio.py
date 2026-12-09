"""Suno MCP audio provider and Suno account OAuth (all HTTP mocked)."""

import base64
import json
import time
import urllib.parse
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.core.audio_settings import (
    audio_api_key,
    is_audio_available,
    normalize_audio_settings,
    public_audio_settings,
)
from backend.core.global_settings import read_server_settings
from backend.core.security import encryption_util
from backend.engine.audio import audio_providers, suno_audio, suno_connection, suno_oauth
from backend.engine.audio.audio_test_runs import check_provider_ready
from backend.engine.audio.comfyui_audio import AudioResult
from tests.server_settings_helpers import seed_server_settings

MCP_URL = "https://api.suno.com/mcp"
AS_URL = "https://auth.suno.example"
REAL_ASYNC_CLIENT = httpx.AsyncClient


def _patch_httpx(monkeypatch, module, handler):
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        module.httpx, "AsyncClient", lambda *args, **kwargs: REAL_ASYNC_CLIENT(transport=transport)
    )


def _rpc(request_id, result, headers=None):
    return httpx.Response(
        200, json={"jsonrpc": "2.0", "id": request_id, "result": result}, headers=headers
    )


class FakeSunoMcp:
    """Mimics the Suno MCP server: session handshake, tools and the audio CDN."""

    def __init__(self, download_answers=None, wait_statuses=None):
        self.calls: list[tuple[str, dict]] = []
        self.download_answers = list(download_answers or [{"url": "https://cdn1.suno.ai/a.mp3"}])
        self.wait_statuses = list(wait_statuses or ["complete"])
        self.initialized = False

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "cdn1.suno.ai":
            return httpx.Response(200, content=b"mp3-bytes", headers={"content-type": "audio/mpeg"})
        assert request.headers["authorization"] == "Bearer test-token"
        body = json.loads(request.content)
        method = body.get("method")
        if method == "initialize":
            return _rpc(body["id"], {"protocolVersion": "2025-06-18"}, {"Mcp-Session-Id": "s-1"})
        assert request.headers.get("mcp-session-id") == "s-1"
        assert request.headers.get("mcp-protocol-version") == "2025-06-18"
        if method == "notifications/initialized":
            self.initialized = True
            return httpx.Response(202)
        assert self.initialized
        if method == "tools/list":
            names = ["audio-create", "audio-wait", "audio-download", "audio-retrieve"]
            return _rpc(body["id"], {"tools": [{"name": n} for n in names]})
        return self._tool_call(body)

    def _tool_call(self, body: dict) -> httpx.Response:
        name, args = body["params"]["name"], body["params"]["arguments"]
        self.calls.append((name, args))
        if name == "audio-create":
            return _rpc(body["id"], {"structuredContent": {"clip_ids": ["clip-1", "clip-2"]}})
        if name == "audio-wait":
            return _rpc(body["id"], {"structuredContent": {"status": self.wait_statuses.pop(0)}})
        text = json.dumps(self.download_answers.pop(0))
        return _rpc(body["id"], {"content": [{"type": "text", "text": text}]})


def test_settings_public_view_hides_tokens_and_drops_v4():
    raw = {
        "enabled": True,
        "provider": "suno",
        "suno_model": "v4",
        "suno_client_id": "client-123",
        "suno_access_token_encrypted": encryption_util.encrypt_key("secret"),
        "suno_refresh_token_encrypted": encryption_util.encrypt_key("refresh"),
        "suno_token_endpoint": "https://x/token",
        "suno_token_expires_at": time.time() + 3600,
    }
    normalized = normalize_audio_settings(raw)
    assert normalized["suno_model"] == ""
    assert is_audio_available(normalized) is True
    public = public_audio_settings(normalized)
    assert "suno_access_token_encrypted" not in public
    assert "suno_refresh_token_encrypted" not in public
    assert "suno_token_endpoint" not in public
    assert public["is_suno_connected"] is True
    assert public_audio_settings({"provider": "suno"})["is_suno_connected"] is False
    assert audio_api_key(None, {"provider": "suno"}) is None


def test_check_provider_ready_needs_connection():
    with pytest.raises(ValueError, match="Suno"):
        check_provider_ready({"provider": "suno"}, None)
    enc = encryption_util.encrypt_key("token")
    check_provider_ready({"provider": "suno", "suno_access_token_encrypted": enc}, None)


def test_state_keeps_the_pkce_verifier_secret():
    endpoints = suno_oauth.SunoOAuthEndpoints(
        authorization_endpoint=f"{AS_URL}/authorize",
        token_endpoint=f"{AS_URL}/token",
        registration_endpoint=None,
    )
    url, state = suno_oauth.build_suno_authorize_url(
        "http://localhost/cb", "cid", resource=MCP_URL, endpoints=endpoints
    )
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(f"{AS_URL}/authorize?")
    assert query["code_challenge_method"] == ["S256"]
    assert query["resource"] == [MCP_URL]
    decoded = suno_oauth.decode_suno_state(state)
    verifier = decoded["verifier"]
    assert verifier not in state
    assert suno_oauth.pkce_s256(verifier) == query["code_challenge"][0]
    assert decoded["token_endpoint"] == f"{AS_URL}/token"


@pytest.mark.asyncio
async def test_discovery_reads_resource_and_server_metadata():
    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://api.suno.com/.well-known/oauth-protected-resource/mcp":
            return httpx.Response(200, json={"authorization_servers": [AS_URL]})
        if url == f"{AS_URL}/.well-known/oauth-authorization-server":
            return httpx.Response(
                200,
                json={
                    "authorization_endpoint": f"{AS_URL}/authorize",
                    "token_endpoint": f"{AS_URL}/token",
                    "registration_endpoint": f"{AS_URL}/register",
                    "code_challenge_methods_supported": ["S256"],
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        endpoints = await suno_oauth.discover_suno_oauth(client, MCP_URL)
    assert endpoints.token_endpoint == f"{AS_URL}/token"
    assert endpoints.registration_endpoint == f"{AS_URL}/register"


@pytest.mark.asyncio
async def test_discovery_falls_back_to_known_endpoints():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(404))
    ) as client:
        endpoints = await suno_oauth.discover_suno_oauth(client, MCP_URL)
    assert endpoints == suno_oauth.FALLBACK_ENDPOINTS


@pytest.mark.asyncio
async def test_registration_asks_for_a_public_client():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["token_endpoint_auth_method"] == "none"
        assert body["grant_types"] == ["authorization_code", "refresh_token"]
        return httpx.Response(201, json={"client_id": "dcr-1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await suno_oauth.register_suno_client(client, "http://localhost/cb") == "dcr-1"


@pytest.mark.asyncio
async def test_expired_token_is_refreshed_and_stored(db_session, monkeypatch):
    stored = {
        "provider": "suno",
        "suno_client_id": "cid",
        "suno_access_token_encrypted": encryption_util.encrypt_key("old-access"),
        "suno_refresh_token_encrypted": encryption_util.encrypt_key("old-refresh"),
        "suno_token_expires_at": time.time() - 10,
    }
    await seed_server_settings(db_session, audio_settings=stored)
    await db_session.commit()
    refresh = AsyncMock(
        return_value={
            "access_token": "new-access",
            "refresh_token": "new-refresh",
            "expires_in": 60 * 60,
        }
    )
    monkeypatch.setattr(suno_oauth, "refresh_suno_token", refresh)

    token = await suno_oauth.get_valid_suno_token(dict(stored), db_session)

    assert token == "new-access"
    assert refresh.call_args.kwargs["refresh_token"] == "old-refresh"
    saved = (await read_server_settings(db_session)).audio_settings
    assert encryption_util.decrypt_key(saved["suno_refresh_token_encrypted"]) == "new-refresh"
    assert saved["suno_token_expires_at"] > time.time()
    # A second caller with the stale copy gets the stored token without a second refresh.
    assert await suno_oauth.get_valid_suno_token(dict(stored), db_session) == "new-access"
    assert refresh.call_count == 1


@pytest.mark.asyncio
async def test_render_uses_mcp_session_and_real_tool_arguments(monkeypatch):
    server = FakeSunoMcp(wait_statuses=["streaming", "complete"])
    _patch_httpx(monkeypatch, suno_audio, server)
    monkeypatch.setattr(suno_audio, "POLL_INTERVAL_SECONDS", 0)

    result = await suno_audio.render_suno(
        "dark ambient tavern",
        access_token="test-token",
        suno_url=MCP_URL,
        duration=45,
        negative_prompt="polka",
        idempotency_key="key-1",
    )

    assert result == AudioResult(data=b"mp3-bytes", extension="mp3")
    name, create = server.calls[0]
    assert name == "audio-create"
    assert create == {
        "idempotency_key": "key-1",
        "title": "TaleWeaver Track",
        "instrumental": True,
        "style": "dark ambient tavern",
        "negative_style": "polka",
        "duration": 45,
    }
    assert [c[0] for c in server.calls[1:]] == ["audio-wait", "audio-wait", "audio-download"]
    assert server.calls[1][1] == {"ids": ["clip-1"], "until": "complete"}
    assert "confirm" not in server.calls[3][1]


@pytest.mark.asyncio
async def test_render_never_spends_download_credits_unless_allowed(monkeypatch):
    server = FakeSunoMcp(download_answers=[{"status": "requires_credit"}])
    _patch_httpx(monkeypatch, suno_audio, server)
    with pytest.raises(ValueError, match="download credit"):
        await suno_audio.render_suno("x", access_token="test-token")

    server = FakeSunoMcp(
        download_answers=[{"status": "requires_credit"}, {"url": "https://cdn1.suno.ai/a.mp3"}]
    )
    _patch_httpx(monkeypatch, suno_audio, server)
    await suno_audio.render_suno("x", access_token="test-token", spend_download_credits=True)
    assert server.calls[-1][1]["confirm"] is True


@pytest.mark.asyncio
async def test_render_reports_a_refused_token(monkeypatch):
    _patch_httpx(monkeypatch, suno_audio, lambda r: httpx.Response(401))
    with pytest.raises(suno_oauth.SunoAuthError):
        await suno_audio.render_suno("x", access_token="bad")


@pytest.mark.asyncio
async def test_sse_answers_are_read(monkeypatch):
    audio = base64.b64encode(b"inline").decode()

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        result = {"protocolVersion": "2025-06-18"}
        if body["method"] == "tools/list":
            result = {
                "tools": [{"name": n} for n in ("audio-create", "audio-wait", "audio-download")]
            }
        if body["method"] == "tools/call":
            result = {"content": [{"type": "audio", "data": audio, "mimeType": "audio/mpeg"}]}
        event = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        return httpx.Response(
            200,
            text=f"event: message\ndata: {event}\n\n",
            headers={"content-type": "text/event-stream"},
        )

    _patch_httpx(monkeypatch, suno_audio, handler)
    result = await suno_audio.render_suno("x", access_token="test-token")
    assert result.data == b"inline"


@pytest.mark.asyncio
async def test_provider_retries_once_with_a_refreshed_token(monkeypatch):
    render = AsyncMock(
        side_effect=[suno_oauth.SunoAuthError("401"), AudioResult(data=b"ok", extension="mp3")]
    )
    tokens = AsyncMock(side_effect=["stale", "fresh"])
    monkeypatch.setattr(suno_audio, "render_suno", render)
    monkeypatch.setattr(suno_oauth, "get_valid_suno_token", tokens)

    data, ext = await audio_providers.render_track(
        {"prompt": "forest", "duration": 45}, {"provider": "suno", "suno_model": "v6"}
    )

    assert (data, ext) == (b"ok", "mp3")
    first, second = render.call_args_list
    assert first.kwargs["access_token"] == "stale"
    assert second.kwargs["access_token"] == "fresh"
    assert first.kwargs["idempotency_key"] == second.kwargs["idempotency_key"]
    assert tokens.call_args_list[1].kwargs == {"force_refresh": True}


@pytest.mark.asyncio
async def test_oauth_endpoints_connect_and_disconnect(auth_client, monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == suno_oauth.SUNO_REGISTRATION_ENDPOINT:
            uris = json.loads(request.content)["redirect_uris"]
            if uris != ["http://127.0.0.1:5173/callback"]:
                return httpx.Response(400, json={"error": "invalid_redirect_uri"})
            return httpx.Response(201, json={"client_id": "api-client"})
        if url == suno_oauth.SUNO_TOKEN_ENDPOINT:
            form = urllib.parse.parse_qs(request.content.decode())
            assert form["resource"] == [MCP_URL]
            assert form["code_verifier"][0]
            return httpx.Response(
                200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600}
            )
        return httpx.Response(404)

    _patch_httpx(monkeypatch, suno_connection, handler)

    start = await auth_client.get(
        "/api/settings/audio/suno/oauth/start", params={"origin": "http://localhost:5173"}
    )
    assert start.status_code == 200
    query = urllib.parse.parse_qs(urllib.parse.urlparse(start.json()["url"]).query)
    assert query["redirect_uri"] == ["http://127.0.0.1:5173/callback"]
    state = query["state"][0]

    callback = await auth_client.get(
        f"/api/settings/audio/suno/oauth/callback?code=c&state={state}", follow_redirects=False
    )
    assert callback.headers["location"].endswith("suno=connected")
    assert (await auth_client.get("/api/settings/audio")).json()["is_suno_connected"] is True

    bad = await auth_client.get(
        "/api/settings/audio/suno/oauth/callback?code=c&state=forged", follow_redirects=False
    )
    assert bad.headers["location"].endswith("suno_error=invalid_state")

    denied = await auth_client.get(
        "/api/settings/audio/suno/oauth/callback?error=//evil.example", follow_redirects=False
    )
    assert denied.headers["location"] == "/admin?section=audio&suno_error=authorization_failed"

    disconnected = await auth_client.post("/api/settings/audio/suno/oauth/disconnect")
    assert disconnected.json()["is_suno_connected"] is False


def test_redirect_candidates_prefer_the_browsers_own_loopback_host():
    assert suno_connection.redirect_candidates("http://127.0.0.1:8000") == [
        "http://127.0.0.1:8000/callback",
        "http://localhost:8000/callback",
    ]
    assert suno_connection.redirect_candidates("https://tw.example.org") == [
        "https://tw.example.org/callback"
    ]
    with pytest.raises(ValueError, match="https or localhost"):
        suno_connection.redirect_candidates("http://192.168.1.20:8000")


@pytest.mark.asyncio
async def test_start_reports_every_refused_redirect_uri(auth_client, monkeypatch):
    _patch_httpx(
        monkeypatch,
        suno_connection,
        lambda r: httpx.Response(400, json={"error": "invalid_redirect_uri"}),
    )
    start = await auth_client.get(
        "/api/settings/audio/suno/oauth/start", params={"origin": "http://localhost:5173"}
    )
    assert start.status_code == 502
    assert "http://localhost:5173/callback" in start.json()["detail"]
    assert "http://127.0.0.1:5173/callback" in start.json()["detail"]


@pytest.mark.asyncio
async def test_download_is_not_repeated_for_an_answer_without_url(monkeypatch):
    server = FakeSunoMcp(download_answers=[{"status": "ok", "title": "Song"}])
    _patch_httpx(monkeypatch, suno_audio, server)
    with pytest.raises(ValueError, match="no file URL.*Song"):
        await suno_audio.render_suno("x", access_token="test-token")
    assert [c[0] for c in server.calls].count("audio-download") == 1


@pytest.mark.asyncio
async def test_download_retries_only_while_processing(monkeypatch):
    server = FakeSunoMcp(download_answers=[{"status": "processing"}] * 10)
    _patch_httpx(monkeypatch, suno_audio, server)
    monkeypatch.setattr(suno_audio, "POLL_INTERVAL_SECONDS", 0)
    with pytest.raises(TimeoutError):
        await suno_audio.render_suno("x", access_token="test-token")
    assert [c[0] for c in server.calls].count("audio-download") == suno_audio.MAX_DOWNLOAD_CALLS


def test_file_url_is_found_nested_or_as_text():
    nested = {"structuredContent": {"download": {"url": "https://cdn1.suno.ai/b.mp3"}}}
    assert suno_audio.find_file_url(nested) == "https://cdn1.suno.ai/b.mp3"
    text = {"content": [{"type": "text", "text": "https://cdn1.suno.ai/c.mp3"}]}
    assert suno_audio.find_file_url(text) == "https://cdn1.suno.ai/c.mp3"
