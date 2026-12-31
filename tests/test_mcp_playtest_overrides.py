"""Tests for temporary playtest setting overrides and their MCP tools."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.core.mcp_settings import generate_mcp_token
from backend.core.playtest_overrides import (
    DEFAULT_TTL_SECONDS,
    begin_playtest_override,
    end_playtest_override,
    get_playtest_override_status,
    playtest_override_path,
    read_active_override_record,
)
from backend.core.tts_preferences import TTS_AUTO_SPEAK_KEY, TTS_PREFERENCES_KEY
from backend.mcp.context import McpRequestContext
from backend.mcp.registry import mcp_registry
from backend.mcp.server import init_mcp_server
from backend.mcp.tools_diagnostics import (
    BeginPlaytestOverrideInput,
    EmptyInput,
    _tool_begin_playtest_override,
    _tool_end_playtest_override,
    _tool_get_playtest_override,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.mcp_token import McpToken
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

OVERRIDE_TOOLS = {
    "begin_playtest_override",
    "get_playtest_override",
    "end_playtest_override",
}


def _ctx(
    features: set[str], *, db: MagicMock | None = None, user: object | None = None
) -> McpRequestContext:
    acting_user = user or SimpleNamespace(
        id="u1",
        username="tester",
        role="admin",
        game_settings=None,
        tts_settings=None,
    )
    return McpRequestContext(
        db=db or MagicMock(),
        user=acting_user,  # type: ignore[arg-type]
        token=None,
        settings={"enabled": True, "allow_destructive": False, "allow_cross_user_access": False},
        effective_features=features,
        auth_method="static_token",
    )


def _mock_db(
    server: ServerSettings | SimpleNamespace,
    user: User | SimpleNamespace,
    session_state: SessionState | SimpleNamespace | None = None,
) -> MagicMock:
    db = MagicMock()
    db.commit = AsyncMock()

    async def _get(model, pk):
        if model is ServerSettings and pk == SERVER_SETTINGS_ID:
            return server
        if model is User and pk == user.id:
            return user
        return None

    async def _execute(_stmt):
        scalar_result = MagicMock()
        scalar_result.scalar_one_or_none.return_value = session_state
        return scalar_result

    db.get = AsyncMock(side_effect=_get)
    db.execute = AsyncMock(side_effect=_execute)
    return db


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    payload: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


def test_playtest_override_tools_gated_by_diagnostics():
    init_mcp_server()
    without_diag = {
        t["name"] for t in mcp_registry.list_tools(_ctx({"read_adventures", "read_sessions"}))
    }
    assert OVERRIDE_TOOLS.isdisjoint(without_diag)

    with_diag = {t["name"] for t in mcp_registry.list_tools(_ctx({"diagnostics"}))}
    assert OVERRIDE_TOOLS.issubset(with_diag)


async def test_begin_rejects_unknown_keys_and_invalid_values(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    server = SimpleNamespace(id=SERVER_SETTINGS_ID, tts_settings={"enabled": True})
    user = SimpleNamespace(id="u1", game_settings=None, tts_settings=None)
    db = _mock_db(server, user)

    with pytest.raises(ValueError, match="Unsupported override key"):
        await begin_playtest_override(db, user=user, overrides={"llm_model": False})

    with pytest.raises(ValueError, match="at least one allowed key"):
        await begin_playtest_override(db, user=user, overrides={})

    with pytest.raises(ValueError, match="must be a boolean"):
        await begin_playtest_override(db, user=user, overrides={"auto_speak": "false"})

    with pytest.raises(ValueError, match="Conflicting values"):
        await begin_playtest_override(
            db, user=user, overrides={"auto_speak": False, "auto_tts": True}
        )

    with pytest.raises(ValueError, match="ttl_seconds"):
        await begin_playtest_override(db, user=user, ttl_seconds=0)

    assert not playtest_override_path().exists()
    db.commit.assert_not_awaited()


async def test_apply_and_exact_restore_with_mock_db_and_session(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    orig_server_tts = {"provider": "elevenlabs", "enabled": True, "auto_speak": True}
    orig_user_prefs = {
        "enabled": True,
        "gm": True,
        "protagonist": False,
        "npcs": True,
        "system": False,
        "readables": False,
    }
    orig_session_auto_speak = {
        "enabled": True,
        "gm": True,
        "protagonist": True,
        "npcs": False,
        "system": True,
        "readables": False,
    }
    server = SimpleNamespace(id=SERVER_SETTINGS_ID, tts_settings=dict(orig_server_tts))
    user = SimpleNamespace(
        id="u1",
        username="tester",
        role="admin",
        game_settings={"clock_format": "24h", TTS_PREFERENCES_KEY: dict(orig_user_prefs)},
        tts_settings=dict(orig_server_tts),
    )
    state = SimpleNamespace(
        session_id="sess-123",
        entity_states={"door_1": {"open": True}, TTS_AUTO_SPEAK_KEY: dict(orig_session_auto_speak)},
    )
    game = SimpleNamespace(id="sess-123", user_id="u1")
    db = _mock_db(server, user, state)
    ctx = _ctx({"diagnostics"}, db=db, user=user)

    with patch(
        "backend.core.playtest_overrides._resolve_session_and_state",
        new=AsyncMock(return_value=(game, state, user)),
    ):
        started = await _tool_begin_playtest_override(
            ctx, BeginPlaytestOverrideInput(session_id="sess-123")
        )

    assert started["status"] == "active"
    assert started["ttl_seconds"] == DEFAULT_TTL_SECONDS
    assert started["remaining_ttl_seconds"] == DEFAULT_TTL_SECONDS
    assert started["session_ids"] == ["sess-123"]
    assert server.tts_settings == {"provider": "elevenlabs", "enabled": False, "auto_speak": False}
    assert user.game_settings["clock_format"] == "24h"
    assert user.game_settings[TTS_PREFERENCES_KEY]["enabled"] is False
    assert user.game_settings[TTS_PREFERENCES_KEY]["gm"] is False
    assert state.entity_states["door_1"] == {"open": True}
    assert state.entity_states[TTS_AUTO_SPEAK_KEY]["enabled"] is False
    assert state.entity_states[TTS_AUTO_SPEAK_KEY]["npcs"] is False
    assert playtest_override_path().is_file()

    status = await _tool_get_playtest_override(ctx, EmptyInput())
    assert status["active"] is True
    assert status["overrides"] == {"auto_speak": False}

    # Simulated mid-playtest progress on an unrelated key must survive restore.
    state.entity_states["chest_1"] = {"opened": True}

    ended = await _tool_end_playtest_override(ctx, EmptyInput())
    assert ended["status"] == "restored"
    assert ended["restored"] is True
    assert ended["was_active"] is True
    assert server.tts_settings == orig_server_tts
    assert user.game_settings == {"clock_format": "24h", TTS_PREFERENCES_KEY: orig_user_prefs}
    assert state.entity_states == {
        "door_1": {"open": True},
        "chest_1": {"opened": True},
        TTS_AUTO_SPEAK_KEY: orig_session_auto_speak,
    }
    assert not playtest_override_path().exists()


async def test_restore_handles_initially_none_and_missing_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    server = SimpleNamespace(id=SERVER_SETTINGS_ID, tts_settings=None)
    user = SimpleNamespace(id="u1", game_settings=None, tts_settings=None)
    state = SimpleNamespace(session_id="sess-empty", entity_states={"lever": {"on": False}})
    game = SimpleNamespace(id="sess-empty", user_id="u1")
    db = _mock_db(server, user, state)

    with patch(
        "backend.core.playtest_overrides._resolve_session_and_state",
        new=AsyncMock(return_value=(game, state, user)),
    ):
        await begin_playtest_override(
            db, user=user, overrides={"auto_tts": False}, session_id="sess-empty"
        )

    assert server.tts_settings == {"enabled": False, "auto_speak": False}
    assert user.game_settings[TTS_PREFERENCES_KEY]["enabled"] is False
    assert TTS_AUTO_SPEAK_KEY in state.entity_states

    res = await end_playtest_override(db, acting_user=user)
    assert res["restored"] is True
    assert server.tts_settings is None
    assert user.game_settings is None
    assert state.entity_states == {"lever": {"on": False}}


async def test_reapplying_active_override_preserves_original_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    server = SimpleNamespace(
        id=SERVER_SETTINGS_ID, tts_settings={"enabled": True, "auto_speak": True}
    )
    user = SimpleNamespace(id="u1", game_settings=None, tts_settings=None)
    state = SimpleNamespace(session_id="sess-2", entity_states={})
    game = SimpleNamespace(id="sess-2", user_id="u1")
    db = _mock_db(server, user, state)

    await begin_playtest_override(db, user=user, ttl_seconds=100)
    with patch(
        "backend.core.playtest_overrides._resolve_session_and_state",
        new=AsyncMock(return_value=(game, state, user)),
    ):
        second = await begin_playtest_override(db, user=user, ttl_seconds=500, session_id="sess-2")

    assert second["ttl_seconds"] == 500
    assert second["session_ids"] == ["sess-2"]

    await end_playtest_override(db, acting_user=user)
    assert server.tts_settings == {"enabled": True, "auto_speak": True}
    assert user.game_settings is None
    assert state.entity_states == {}


async def test_idempotent_restore_and_safe_when_none_active(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    server = SimpleNamespace(id=SERVER_SETTINGS_ID, tts_settings={"enabled": True})
    user = SimpleNamespace(id="u1", game_settings=None, tts_settings=None)
    db = _mock_db(server, user)

    first_empty = await end_playtest_override(db, acting_user=user)
    assert first_empty["status"] == "none_active"
    assert first_empty["restored"] is False
    db.commit.assert_not_awaited()

    await begin_playtest_override(db, user=user)
    restored = await end_playtest_override(db, acting_user=user)
    second_restore = await end_playtest_override(db, acting_user=user)

    assert restored["restored"] is True
    assert second_restore["status"] == "none_active"
    assert second_restore["restored"] is False


async def test_ttl_expiry_auto_expires_and_restores_on_read(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    t0 = datetime(2026, 12, 31, 12, 0, 0, tzinfo=UTC)
    server = SimpleNamespace(
        id=SERVER_SETTINGS_ID, tts_settings={"enabled": True, "auto_speak": True}
    )
    user = SimpleNamespace(
        id="u1",
        game_settings={TTS_PREFERENCES_KEY: {"enabled": True, "gm": True}},
        tts_settings=None,
    )
    db = _mock_db(server, user)

    await begin_playtest_override(db, user=user, ttl_seconds=60, now=t0)
    assert read_active_override_record(now=t0 + timedelta(seconds=30)) is not None
    mid_status = await get_playtest_override_status(db, now=t0 + timedelta(seconds=30))
    assert mid_status["active"] is True
    assert mid_status["remaining_ttl_seconds"] == 30

    # Synchronous read auto-expires once past TTL.
    expired_time = t0 + timedelta(seconds=61)
    assert read_active_override_record(now=expired_time) is None

    # Status check auto-restores DB values and removes the persisted file.
    status_after = await get_playtest_override_status(db, acting_user=user, now=expired_time)
    assert status_after["active"] is False
    assert status_after["expired"] is True
    assert status_after["auto_restored"] is True
    assert status_after["remaining_ttl_seconds"] == 0
    assert server.tts_settings == {"enabled": True, "auto_speak": True}
    assert user.game_settings == {TTS_PREFERENCES_KEY: {"enabled": True, "gm": True}}
    assert not playtest_override_path().exists()


async def _seed_playtest_world() -> dict[str, str]:
    plain, prefix, digest = generate_mcp_token()
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            tts_settings={"enabled": True, "auto_speak": True, "provider": "google"},
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "play_adventures": True,
                    "diagnostics": True,
                },
            },
        )
        user = User(username="playtester", hashed_password="x", role="admin")
        db.add(user)
        await db.flush()
        db.add(
            McpToken(
                name="Playtest Token",
                token_prefix=prefix,
                token_hash=digest,
                user_id=user.id,
            )
        )
        tpl = AdventureTemplate(
            owner_id=user.id,
            title="Quiet Harbor",
            origin_id="quiet-harbor",
            is_ready=True,
            creation_status="Ready",
        )
        db.add(tpl)
        await db.flush()
        db.add(Avatar(user_id=user.id, template_id=tpl.id, name="Ada", role="Investigator"))
        db.add(
            WorldScene(
                id="PIER",
                template_id=tpl.id,
                label="Old Pier",
                description="Sea mist drifts quietly.",
            )
        )
        await db.commit()
        return {"token": plain, "template_id": tpl.id}


async def _call_mcp(client, token: str, tool_name: str, arguments: dict) -> dict:
    res = await client.post(
        "/mcp",
        json=_rpc("tools/call", {"name": tool_name, "arguments": arguments}),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    return res.json()["result"]


async def test_mcp_http_playtest_override_suppresses_tts_for_config_and_new_sessions(
    client, setup_test_db, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    seeded = await _seed_playtest_world()
    tok = seeded["token"]
    tpl_id = seeded["template_id"]
    app_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'playtester'})}"}

    # 1. Unknown key rejected cleanly via MCP.
    bad_res = await _call_mcp(
        client, tok, "begin_playtest_override", {"overrides": {"nope": False}}
    )
    assert bad_res["isError"] is True

    # 2. Begin override.
    begin_res = await _call_mcp(client, tok, "begin_playtest_override", {"ttl_seconds": 120})
    begin_sc = begin_res["structuredContent"]
    assert begin_sc["active"] is True
    assert begin_sc["ttl_seconds"] == 120
    assert json.loads(playtest_override_path().read_text(encoding="utf-8"))["ttl_seconds"] == 120

    # 3. Server settings endpoint reports TTS + Auto-Speak disabled.
    cfg_during = await client.get(
        "/api/settings?include_available_constants=false", headers=app_headers
    )
    assert cfg_during.status_code == 200
    assert cfg_during.json()["tts_settings"]["enabled"] is False
    assert cfg_during.json()["tts_settings"]["auto_speak"] is False

    # 4. Starting a new session inherits disabled Auto-Speak flags.
    start_res = await _call_mcp(client, tok, "start_game_session", {"adventure": tpl_id})
    session_id = start_res["structuredContent"]["session_id"]
    auto_speak_sheet = start_res["structuredContent"]["view"]["sheet"]["tts_auto_speak"]
    assert auto_speak_sheet["enabled"] is False
    assert auto_speak_sheet["gm"] is False
    assert auto_speak_sheet["npcs"] is False

    # 5. Status check reports active override; end override restores server & user settings.
    status_res = await _call_mcp(client, tok, "get_playtest_override", {})
    assert status_res["structuredContent"]["active"] is True

    end_res = await _call_mcp(client, tok, "end_playtest_override", {})
    assert end_res["structuredContent"]["restored"] is True

    end_again = await _call_mcp(client, tok, "end_playtest_override", {})
    assert end_again["structuredContent"]["status"] == "none_active"

    cfg_after = await client.get(
        "/api/settings?include_available_constants=false", headers=app_headers
    )
    assert cfg_after.status_code == 200
    assert cfg_after.json()["tts_settings"]["enabled"] is True
    assert cfg_after.json()["tts_settings"]["auto_speak"] is True

    # 6. Existing session with enabled Auto-Speak can be targeted by session_id and restored.
    async with TestSessionLocal() as db:
        from sqlalchemy import select

        sess_state = (
            await db.execute(select(SessionState).where(SessionState.session_id == session_id))
        ).scalar_one()
        sess_state.entity_states = {
            **(sess_state.entity_states or {}),
            TTS_AUTO_SPEAK_KEY: {"enabled": True, "gm": True, "protagonist": True, "npcs": True},
        }
        await db.commit()

    sess_begin = await _call_mcp(client, tok, "begin_playtest_override", {"session_id": session_id})
    assert sess_begin["structuredContent"]["session_ids"] == [session_id]

    view_during = await _call_mcp(client, tok, "get_player_view", {"session_id": session_id})
    assert view_during["structuredContent"]["sheet"]["tts_auto_speak"]["enabled"] is False

    await _call_mcp(client, tok, "end_playtest_override", {})
    view_after = await _call_mcp(client, tok, "get_player_view", {"session_id": session_id})
    assert view_after["structuredContent"]["sheet"]["tts_auto_speak"] == {
        "enabled": True,
        "gm": True,
        "protagonist": True,
        "npcs": True,
    }
