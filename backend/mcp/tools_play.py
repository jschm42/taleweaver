"""MCP tools for actively playing and playtesting TaleWeaver adventures."""

from __future__ import annotations

import json
from typing import Any, Optional, cast
from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.agent_turn_stream import stream_agent_turn
from backend.api.routes.adventures.chat_snapshot import build_session_map
from backend.api.routes.adventures.dialog_routes import PENDING_DIALOG_DETAIL
from backend.api.routes.adventures.dialog_service import DialogChoiceResolver
from backend.api.routes.adventures.hero_start import start_with_hero
from backend.core.turn_key_preflight import ensure_turn_providers_available
from backend.engine.adventures.adventure_updates import (
    check_template_update,
    scan_available_adventure_files,
)
from backend.engine.agent.agent_actions import execute_agent_action, load_scene_exits
from backend.engine.agent.agent_change_log import describe_changes, take_snapshot
from backend.engine.agent.agent_logic import AgentService
from backend.engine.agent.agent_settings import (
    AgentSettingsUpdate,
    activate_with_defaults,
    apply_settings_update,
    build_agent_snapshot,
)
from backend.engine.agent.agent_world_view import lock_hint
from backend.engine.characters.hero_choice import (
    HeroChoiceRequiredError,
    NoCharactersError,
    UnknownHeroError,
    resolve_hero_id,
)
from backend.engine.characters.roster import load_roster
from backend.engine.rules.exit_access import closure_of
from backend.engine.scripting.dialog import client_dialog, pending_dialog
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.world.exit_labels import exit_display_name
from backend.mcp.context import McpRequestContext
from backend.mcp.registry import ToolSpec, mcp_registry
from backend.models.avatar import Avatar
from backend.models.chat import ChatMessage
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldScene
from backend.services.inspection_service import resolve_adventure_template


class StartGameSessionInput(BaseModel):
    adventure: str = Field(
        ..., min_length=1, description="Template ID, origin_id, or title substring."
    )
    hero_id: Optional[str] = Field(
        default=None,
        max_length=60,
        description="Optional protagonist preset or library hero ID.",
    )
    include_map: bool = Field(
        default=False, description="Include the known player map in the returned view."
    )


class PlayerViewInput(BaseModel):
    session_id: str = Field(..., min_length=1, description="Game session ID or unique prefix.")
    include_map: bool = Field(
        default=True, description="Include the known player map (visited scenes and exits)."
    )
    history_limit: int = Field(
        default=10, ge=0, le=50, description="Number of most recent chat turns to include."
    )


class PlayTurnInput(BaseModel):
    session_id: str = Field(..., min_length=1, description="Game session ID or unique prefix.")
    action: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description=(
            "Player action text or command (supports /go, /travel, /unlock, /open, "
            "/take, /put, /give, /flip, /say, /talent, etc.)."
        ),
    )
    language: Optional[str] = Field(default=None, description="Optional response language hint.")


class AnswerDialogChoiceInput(BaseModel):
    session_id: str = Field(..., min_length=1, description="Game session ID or unique prefix.")
    dialog_id: str = Field(..., min_length=1, max_length=64, description="Open dialog ID.")
    index: int = Field(..., ge=0, description="0-based index of the chosen option.")
    language: Optional[str] = Field(default=None, description="Optional response language hint.")


class RunPlayAgentTurnInput(BaseModel):
    session_id: str = Field(..., min_length=1, description="Game session ID or unique prefix.")
    instruction: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional instruction to give the Play-Agent before this step (empty clears).",
    )
    personality: Optional[str] = Field(
        default=None,
        description="Optional personality override (casual, bureaucrat, powerplayer, custom).",
    )
    dialogue_level: Optional[str] = Field(
        default=None,
        description="Optional dialogue level override (taciturn, normal, talkative, roleplay).",
    )
    enable_if_inactive: bool = Field(
        default=True,
        description="Automatically activate the Play-Agent on the session if it is currently off.",
    )


def _parse_sse_events(chunks: list[str]) -> dict[str, Any]:
    """Parse SSE text chunks emitted by GameTurnManager / stream_agent_turn."""
    result: dict[str, Any] = {
        "narration": "",
        "thought": "",
        "player_action": "",
        "status_messages": [],
        "system_messages": [],
        "error_events": [],
        "final": None,
        "agent_state": None,
    }
    narration_parts: list[str] = []
    for chunk in chunks:
        event_name, payload = _decode_sse_block(chunk)
        if payload is None:
            continue
        _apply_sse_event(result, narration_parts, event_name, payload)
    result["narration"] = "".join(narration_parts).strip()
    return result


def _decode_sse_block(chunk: str) -> tuple[str, Any]:
    event_name = ""
    data_lines: list[str] = []
    for line in chunk.splitlines():
        if line.startswith("event:"):
            event_name = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:") :].strip())
    if not data_lines:
        return event_name, None
    raw = "\n".join(data_lines)
    try:
        return event_name, json.loads(raw)
    except json.JSONDecodeError:
        return event_name, {"content": raw}


def _apply_sse_event(
    result: dict[str, Any],
    narration_parts: list[str],
    event_name: str,
    payload: Any,
) -> None:
    if not isinstance(payload, dict):
        return
    if event_name == "delta":
        narration_parts.append(str(payload.get("content") or payload.get("delta") or ""))
    elif event_name == "thought":
        result["thought"] = str(payload.get("content") or "")
    elif event_name == "player_action":
        result["player_action"] = str(payload.get("content") or "")
    elif event_name == "status":
        result["status_messages"].append(str(payload.get("content") or ""))
    elif event_name == "system":
        result["system_messages"].append(str(payload.get("content") or ""))
    elif event_name == "error":
        result["error_events"].append(payload)
    elif event_name == "final":
        result["final"] = payload
    elif event_name == "agent_state":
        result["agent_state"] = payload


async def _resolve_session(
    db: AsyncSession, session_id: str, owner_id: Optional[str]
) -> GameSession:
    stmt = select(GameSession).where(GameSession.id == session_id)
    if owner_id is not None:
        stmt = stmt.where(GameSession.user_id == owner_id)
    exact = (await db.execute(stmt)).scalars().first()
    if exact is not None:
        return exact

    prefix_stmt = select(GameSession).where(GameSession.id.startswith(session_id))
    if owner_id is not None:
        prefix_stmt = prefix_stmt.where(GameSession.user_id == owner_id)
    matches = list((await db.execute(prefix_stmt.limit(10))).scalars().all())
    if not matches:
        raise LookupError(f"No game session matches '{session_id}'.")
    if len(matches) > 1:
        options = ", ".join(str(m.id) for m in matches)
        raise ValueError(f"'{session_id}' matches multiple sessions: {options}")
    return matches[0]


async def _open_manager(ctx: McpRequestContext, session_id: str) -> GameTurnManager:
    session = await _resolve_session(ctx.db, session_id, ctx.scoped_owner_id)
    game_id = str(session.id)
    manager = GameTurnManager(ctx.db, game_id, ctx.user)
    if not await manager.initialize():
        raise LookupError(f"Game session '{game_id}' could not be initialized.")
    return manager


def _loaded_parts(manager: GameTurnManager) -> tuple[SessionState, Avatar]:
    if manager.state is None or manager.avatar is None:
        raise LookupError(f"Game session '{manager.game_id}' state is not loaded.")
    return manager.state, manager.avatar


async def _visible_exits(
    db: AsyncSession, game_id: str, scene_id: Optional[str], state: Any = None
) -> list[dict]:
    scene_exits = await load_scene_exits(db, game_id, scene_id, state)
    items: list[dict[str, Any]] = []
    for scene_exit in scene_exits:
        ex = scene_exit.exit
        raw_label = str(ex.label) if ex.label is not None else None
        label = exit_display_name(raw_label, scene_exit.target_label)
        entry: dict[str, Any] = {
            "id": ex.id,
            "label": label,
            "to_scene_label": scene_exit.target_label,
            "is_locked": bool(ex.is_locked),
        }
        closure = closure_of(ex)
        if closure:
            entry["closed"] = closure.as_dict()
        if ex.is_locked:
            entry["lock_description"] = ex.lock_description or ""
            entry["hint"] = lock_hint(label, ex.code_to_unlock, ex.item_to_unlock)
        items.append(entry)
    return items


async def _recent_messages(db: AsyncSession, game_id: str, limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == game_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
    )
    rows = list(reversed(list(res.scalars().all())))
    return [
        {
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in rows
    ]


async def _build_player_view(
    db: AsyncSession,
    manager: GameTurnManager,
    *,
    include_map: bool = True,
    history_limit: int = 10,
) -> dict[str, Any]:
    state, avatar = _loaded_parts(manager)
    scene_id = str(state.current_scene_id) if state.current_scene_id else None
    scene_row = None
    if scene_id:
        scene_res = await db.execute(
            select(WorldScene).where(
                WorldScene.session_id == manager.game_id,
                WorldScene.id == scene_id,
            )
        )
        scene_row = scene_res.scalars().first()

    entity_states = cast(dict[str, Any] | None, state.entity_states)
    exit_states = cast(dict[str, Any], state.exit_states or {})
    raw_dialog = pending_dialog(entity_states)
    view: dict[str, Any] = {
        "session_id": manager.game_id,
        "scene": {
            "id": scene_id,
            "label": scene_row.label if scene_row else scene_id,
            "description": scene_row.description if scene_row else "",
        },
        "exits": await _visible_exits(db, manager.game_id, scene_id, state),
        "entities": await AdventureLogic.build_session_entities(db, state),
        "sheet": await AdventureLogic.build_sheet_snapshot(avatar, state, db),
        "combat": AdventureLogic.get_combat_snapshot(state),
        "pending_dialog": client_dialog(raw_dialog) if raw_dialog else None,
        "prompt_suggestions": GameTurnManager.extract_prompt_suggestions(exit_states),
        "terminal_flags": manager._build_terminal_flags_payload(),
        "agent_state": build_agent_snapshot(state, manager.adventure),
    }
    if include_map:
        view["known_map"] = await build_session_map(db, state)
    if history_limit > 0:
        view["recent_chat"] = await _recent_messages(db, manager.game_id, history_limit)
    return cast(dict[str, Any], jsonable_encoder(view))


async def _tool_start_game_session(
    ctx: McpRequestContext, args: StartGameSessionInput
) -> dict[str, Any]:
    template = await resolve_adventure_template(
        ctx.db, args.adventure, owner_id=ctx.scoped_owner_id
    )
    if template.owner_id != ctx.user.id and not template.is_ready:
        raise PermissionError("You do not have access to this adventure.")

    files = scan_available_adventure_files()
    update_info = check_template_update(template, files)
    if update_info["is_legacy_format"] or not update_info["can_start"]:
        raise ValueError("This adventure uses an outdated format and cannot be started.")

    try:
        chosen_hero = resolve_hero_id(*await load_roster(ctx.db, template), args.hero_id)
    except (NoCharactersError, HeroChoiceRequiredError, UnknownHeroError) as exc:
        raise ValueError(str(exc)) from None

    started = await start_with_hero(ctx.db, template, ctx.user, chosen_hero, False)
    manager = await _open_manager(ctx, started["game_id"])
    return {
        "session_id": started["game_id"],
        "template_id": template.id,
        "title": template.title,
        "hero_id": chosen_hero,
        "view": await _build_player_view(
            ctx.db, manager, include_map=args.include_map, history_limit=5
        ),
    }


async def _tool_get_player_view(ctx: McpRequestContext, args: PlayerViewInput) -> dict[str, Any]:
    manager = await _open_manager(ctx, args.session_id)
    return await _build_player_view(
        ctx.db,
        manager,
        include_map=args.include_map,
        history_limit=args.history_limit,
    )


async def _tool_play_turn(ctx: McpRequestContext, args: PlayTurnInput) -> dict[str, Any]:
    ensure_turn_providers_available(ctx.user)
    manager = await _open_manager(ctx, args.session_id)
    state, avatar = _loaded_parts(manager)
    if pending_dialog(cast(dict[str, Any] | None, state.entity_states)) is not None:
        raise ValueError(PENDING_DIALOG_DETAIL)

    turn_id = uuid4().hex
    before = await take_snapshot(ctx.db, manager.game_id, str(avatar.id))
    outcome = await execute_agent_action(manager, args.action)

    if outcome.turn_command is None:
        message = outcome.message or ""
        await manager._save_chat_message("player", args.action)
        await manager._save_chat_message("system", message)
        await ctx.db.commit()
        changes = await describe_changes(ctx.db, manager.game_id, before)
        return {
            "turn_id": turn_id,
            "session_id": manager.game_id,
            "action": args.action,
            "mode": "direct_command",
            "narration": "",
            "system_messages": [message] if message else [],
            "error_events": [],
            "changes": changes or "",
            "view": await _build_player_view(ctx.db, manager, include_map=False, history_limit=0),
        }

    chunks: list[str] = []
    async for chunk in manager.process_turn(outcome.turn_command, language=args.language):
        chunks.append(chunk)
    parsed = _parse_sse_events(chunks)
    changes = await describe_changes(ctx.db, manager.game_id, before)
    return {
        "turn_id": turn_id,
        "session_id": manager.game_id,
        "action": outcome.turn_command,
        "mode": "gm_turn",
        "narration": parsed["narration"],
        "system_messages": parsed["system_messages"],
        "error_events": parsed["error_events"],
        "changes": changes or "",
        "view": await _build_player_view(ctx.db, manager, include_map=False, history_limit=0),
    }


async def _tool_answer_dialog_choice(
    ctx: McpRequestContext, args: AnswerDialogChoiceInput
) -> dict[str, Any]:
    manager = await _open_manager(ctx, args.session_id)
    _state, avatar = _loaded_parts(manager)
    before = await take_snapshot(ctx.db, manager.game_id, str(avatar.id))
    try:
        result = await DialogChoiceResolver(manager).resolve(
            args.dialog_id, args.index, args.language
        )
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from None

    changes = await describe_changes(ctx.db, manager.game_id, before)
    return {
        "session_id": manager.game_id,
        "dialog_id": args.dialog_id,
        "index": args.index,
        "messages": result.get("messages", []),
        "changes": changes or "",
        "view": await _build_player_view(ctx.db, manager, include_map=False, history_limit=0),
    }


async def _tool_run_play_agent_turn(
    ctx: McpRequestContext, args: RunPlayAgentTurnInput
) -> dict[str, Any]:
    ensure_turn_providers_available(ctx.user)
    manager = await _open_manager(ctx, args.session_id)
    state, _avatar = _loaded_parts(manager)
    agent_state = AgentService.get_agent_state(state)
    changed = False

    if not agent_state.get("active", False):
        if not args.enable_if_inactive:
            raise ValueError("Play-Agent is not active for this session.")
        activate_with_defaults(state, ctx.user.llm_settings, args.personality)
        changed = True

    update = AgentSettingsUpdate(
        instruction=args.instruction,
        personality=args.personality,
        dialogue_level=args.dialogue_level,
    )
    if update.model_dump(exclude_none=True):
        apply_settings_update(state, update, ctx.user.llm_settings)
        changed = True

    if changed:
        await ctx.db.commit()

    chunks: list[str] = []
    async for chunk in stream_agent_turn(manager.game_id, ctx.user):
        chunks.append(chunk)

    parsed = _parse_sse_events(chunks)
    return {
        "session_id": manager.game_id,
        "thought": parsed["thought"],
        "action": parsed["player_action"],
        "narration": parsed["narration"],
        "system_messages": parsed["system_messages"],
        "error_events": parsed["error_events"],
        "agent_state": parsed["agent_state"],
        "final": parsed["final"],
    }


def register_play_tools() -> None:
    """Register gameplay and playtesting MCP tools."""
    mcp_registry.register_tool(
        ToolSpec(
            name="get_player_view",
            description=(
                "Read the player-visible view of a game session (scene, exits without lock codes, "
                "entities, inventory, combat, quests, pending dialog, known map, recent chat)."
            ),
            feature="read_sessions",
            input_model=PlayerViewInput,
            handler=_tool_get_player_view,
            read_only=True,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="start_game_session",
            description=(
                "Start a new playable game session for an adventure template (uses LLM quota "
                "when turns are played). Returns session_id and initial player view."
            ),
            feature="play_adventures",
            input_model=StartGameSessionInput,
            handler=_tool_start_game_session,
            read_only=False,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="play_turn",
            description=(
                "Execute one player turn or command (/go, /travel, /unlock, /open, /take, /use, "
                "/say, free text). Returns narration, system notes, error events, world diff, "
                "and updated player view."
            ),
            feature="play_adventures",
            input_model=PlayTurnInput,
            handler=_tool_play_turn,
            read_only=False,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="answer_dialog_choice",
            description=(
                "Answer an open choice dialog (tw.dialog.choose) by dialog_id and 0-based option "
                "index. Returns resulting messages, world diff, and updated player view."
            ),
            feature="play_adventures",
            input_model=AnswerDialogChoiceInput,
            handler=_tool_answer_dialog_choice,
            read_only=False,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="run_play_agent_turn",
            description=(
                "Run one step of TaleWeaver's built-in Play-Agent (optionally activating it and "
                "setting an instruction, personality, or dialogue level). Returns thought, action, "
                "narration, system notes, errors, and final state."
            ),
            feature="play_adventures",
            input_model=RunPlayAgentTurnInput,
            handler=_tool_run_play_agent_turn,
            read_only=False,
        )
    )
