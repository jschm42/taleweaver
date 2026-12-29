"""Tests for MCP gameplay & playtesting tools (``backend/mcp/tools_play.py``)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.core.mcp_settings import McpFeatureFlags, effective_mcp_features
from backend.mcp.context import McpRequestContext, _scoped_features
from backend.mcp.registry import mcp_registry
from backend.mcp.server import init_mcp_server
from backend.mcp.tools_play import (
    PlayTurnInput,
    _parse_sse_events,
    _tool_play_turn,
    _visible_exits,
)

PLAY_WRITE_TOOLS = {
    "start_game_session",
    "play_turn",
    "answer_dialog_choice",
    "run_play_agent_turn",
}


def _ctx_with_features(features: set[str]) -> McpRequestContext:
    user = SimpleNamespace(id="u1", username="tester", role="user", llm_settings={})
    return McpRequestContext(
        db=MagicMock(),
        user=user,
        token=None,
        settings={"enabled": True, "allow_destructive": False, "allow_cross_user_access": False},
        effective_features=features,
        auth_method="static_token",
    )


def test_play_adventures_defaults_off():
    flags = McpFeatureFlags()
    assert flags.play_adventures is False
    effective = effective_mcp_features({"enabled": True, "features": flags.model_dump()})
    assert "play_adventures" not in effective
    assert "read_sessions" in effective


def test_play_tool_discovery_respects_feature_flag():
    init_mcp_server()
    read_only_names = {
        t["name"] for t in mcp_registry.list_tools(_ctx_with_features({"read_sessions"}))
    }
    assert "get_player_view" in read_only_names
    assert PLAY_WRITE_TOOLS.isdisjoint(read_only_names)

    play_names = {
        t["name"] for t in mcp_registry.list_tools(_ctx_with_features({"play_adventures"}))
    }
    assert PLAY_WRITE_TOOLS.issubset(play_names)
    assert "get_player_view" not in play_names


def test_oauth_scopes_gate_play_adventures():
    effective = {"read_sessions", "play_adventures"}
    assert _scoped_features(effective, {"mcp:read"}) == {"read_sessions"}
    assert _scoped_features(effective, {"mcp:write"}) == {"play_adventures"}


def test_parse_sse_events_collects_narration_errors_and_final():
    chunks = [
        'event: thought\ndata: {"content": "Check the locked door"}\n\n',
        'event: player_action\ndata: {"content": "/open door"}\n\n',
        'event: status\ndata: {"content": "Working..."}\n\n',
        'event: delta\ndata: {"content": "The door "}\n\n',
        'event: delta\ndata: {"content": "creaks open."}\n\n',
        'event: system\ndata: {"content": "Door unlocked."}\n\n',
        'event: error\ndata: {"detail": "Script failed", "retryable": false}\n\n',
        'event: final\ndata: {"status": "success"}\n\n',
    ]
    parsed = _parse_sse_events(chunks)
    assert parsed["thought"] == "Check the locked door"
    assert parsed["player_action"] == "/open door"
    assert parsed["status_messages"] == ["Working..."]
    assert parsed["narration"] == "The door creaks open."
    assert parsed["system_messages"] == ["Door unlocked."]
    assert parsed["error_events"] == [{"detail": "Script failed", "retryable": False}]
    assert parsed["final"] == {"status": "success"}


async def test_visible_exits_hides_secret_codes_and_key_items():
    fake_exit = SimpleNamespace(
        id="ex1",
        label="Vault Door",
        is_locked=True,
        lock_description="A brass keypad.",
        code_to_unlock="9482",
        item_to_unlock="secret_key",
    )
    scene_exit = SimpleNamespace(exit=fake_exit, target_label="Vault")
    # autospec: a changed signature of the shared loader must fail here.
    with patch("backend.mcp.tools_play.load_scene_exits", autospec=True) as load:
        load.return_value = [scene_exit]
        exits = await _visible_exits(MagicMock(), "s1", "hall", SimpleNamespace())

    assert len(exits) == 1
    assert exits[0]["is_locked"] is True
    assert exits[0]["lock_description"] == "A brass keypad."
    assert "9482" not in str(exits[0])
    assert "secret_key" not in str(exits[0])
    assert "closed" not in exits[0]


async def test_visible_exits_tell_when_a_closed_way_opens():
    shop = SimpleNamespace(
        id="ex2", label="Shop", is_locked=False, closed_note="closed, opens 08:00"
    )
    scene_exit = SimpleNamespace(exit=shop, target_label="Shop")
    with patch("backend.mcp.tools_play.load_scene_exits", autospec=True) as load:
        load.return_value = [scene_exit]
        exits = await _visible_exits(MagicMock(), "s1", "street", SimpleNamespace())

    assert exits[0]["closed"] == "closed, opens 08:00"


async def test_play_turn_rejects_when_dialog_is_pending():
    manager = MagicMock()
    manager.state = SimpleNamespace(entity_states={"__pending_dialog__": {"id": "d1"}})
    ctx = _ctx_with_features({"play_adventures"})

    with (
        patch("backend.mcp.tools_play.ensure_turn_providers_available"),
        patch("backend.mcp.tools_play._open_manager", new=AsyncMock(return_value=manager)),
        patch("backend.mcp.tools_play.pending_dialog", return_value={"id": "d1"}),
        pytest.raises(ValueError, match="open choice"),
    ):
        await _tool_play_turn(ctx, PlayTurnInput(session_id="s1", action="look around"))


async def test_play_turn_executes_direct_command_and_returns_diff():
    manager = MagicMock()
    manager.game_id = "s1"
    manager.avatar = SimpleNamespace(id="av1")
    manager.state = SimpleNamespace(entity_states={})
    manager._save_chat_message = AsyncMock()

    ctx = _ctx_with_features({"play_adventures"})
    ctx.db.commit = AsyncMock()
    outcome = SimpleNamespace(turn_command=None, message="You unlock the gate.")
    fake_view = {"session_id": "s1", "scene": {"id": "yard"}}

    with (
        patch("backend.mcp.tools_play.ensure_turn_providers_available"),
        patch("backend.mcp.tools_play._open_manager", new=AsyncMock(return_value=manager)),
        patch("backend.mcp.tools_play.pending_dialog", return_value=None),
        patch("backend.mcp.tools_play.take_snapshot", new=AsyncMock(return_value={})),
        patch("backend.mcp.tools_play.execute_agent_action", new=AsyncMock(return_value=outcome)),
        patch(
            "backend.mcp.tools_play.describe_changes",
            new=AsyncMock(return_value="Unlocked: gate"),
        ),
        patch("backend.mcp.tools_play._build_player_view", new=AsyncMock(return_value=fake_view)),
    ):
        result = await _tool_play_turn(ctx, PlayTurnInput(session_id="s1", action="/unlock gate"))

    assert result["mode"] == "direct_command"
    assert result["system_messages"] == ["You unlock the gate."]
    assert result["changes"] == "Unlocked: gate"
    assert result["view"] == fake_view
    assert manager._save_chat_message.await_count == 2
    ctx.db.commit.assert_awaited_once()


def test_parse_sse_events_collects_chunk_narration():
    from backend.mcp.tools_play import _parse_sse_events

    parsed = _parse_sse_events(
        [
            'event: chunk\ndata: {"content": "Rain on the window. "}\n\n',
            'event: chunk\ndata: {"content": "The door opens."}\n\n',
        ]
    )

    assert parsed["narration"] == "Rain on the window. The door opens."
