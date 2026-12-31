"""Autonomous play-agent turn: decide an action from walkthrough & state, then play it."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from backend.api.routes.adventures.dialog_service import (
    CHOICE_MESSAGE_PREFIX,
    DialogChoiceResolver,
)
from backend.core import database as core_database
from backend.core.global_settings import apply_global_settings
from backend.engine.agent.agent_access import is_debug_session
from backend.engine.agent.agent_actions import execute_agent_action
from backend.engine.agent.agent_change_log import (
    WorldSnapshot,
    describe_changes,
    take_snapshot,
)
from backend.engine.agent.agent_combat import decide_combat_turn
from backend.engine.agent.agent_dialog import decide_dialog_option
from backend.engine.agent.agent_logic import AgentDecision, AgentService
from backend.engine.agent.agent_memory import apply_memory_updates
from backend.engine.agent.agent_settings import build_agent_snapshot
from backend.engine.agent.agent_travel import next_travel_step
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.scripting.dialog_line import choice_text
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.turn.turn_transaction import reload_after_wait
from backend.models.chat import ChatMessage
from backend.models.user import User

logger = logging.getLogger(__name__)

MAX_AGENT_FAILURES = 3


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


async def ensure_agent_active(game_id: str, current_user: User) -> None:
    """Pre-flight check raising direct HTTP errors before the stream starts."""
    # Resolved at call time: tests swap the session factory on the database module.
    async with core_database.AsyncSessionLocal() as db:
        manager = GameTurnManager(db, game_id, current_user)
        if not await manager.initialize():
            raise HTTPException(status_code=404, detail="Game session not found.")
        agent_state = AgentService.get_agent_state(manager.state)
        if not agent_state.get("active", False):
            raise HTTPException(status_code=400, detail="Agent is not enabled for this session.")


async def _decide(db, game_id: str, current_user: User, manager: GameTurnManager):
    """Returns (decision or None, whether the decision call failed).

    Fights and loot phases are played by the deterministic combat tactician.
    """
    try:
        if manager._has_combat_phase():
            return await decide_combat_turn(manager), False
        travel_step = await next_travel_step(manager)
        if travel_step:
            # A running trip continues without asking the LLM.
            thought, action = travel_step
            return AgentDecision(
                thoughts=thought, action=action, is_stuck_or_bug=False, issue_description=""
            ), False
        decision = await AgentService.get_decision(
            db, game_id, current_user, manager.state, manager.avatar, manager.adventure, manager
        )
        await reload_after_wait(manager)
    except asyncio.CancelledError:
        logger.info("Agent turn stream cancelled during LLM decision call.")
        await db.rollback()
        raise
    except Exception:
        logger.exception("Agent decision failed")
        return None, True
    return decision, False


def _issue_description(decision: Any, decision_failed: bool) -> str:
    if decision:
        return decision.issue_description
    if decision_failed:
        return "Agent decision generation failed due to an internal error."
    return "Agent did not return a valid decision."


async def _recent_history_summary(db, game_id: str) -> str:
    hist_res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == game_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(5)
    )
    recent_msgs = list(reversed(list(hist_res.scalars().all())))
    return " | ".join(f"{m.role}: {m.content}" for m in recent_msgs)


def _issue_message(state: Any, description: str, decision_failed: bool, failures: int) -> str:
    """Technical details in debug mode; a short note for regular players."""
    if is_debug_session(state):
        msg = f"Agent issue detected: {description} (Attempt {failures}/{MAX_AGENT_FAILURES})"
    elif decision_failed:
        msg = (
            f"The Play-Agent could not decide on a next step (try {failures}/{MAX_AGENT_FAILURES})."
        )
    else:
        msg = f"The Play-Agent is stuck: {description} (try {failures}/{MAX_AGENT_FAILURES})"
    if failures >= MAX_AGENT_FAILURES:
        msg += " - The Play-Agent has stopped; you are back in control."
    return msg


async def _agent_issue_events(
    db, game_id: str, manager: GameTurnManager, decision: Any, decision_failed: bool
) -> AsyncGenerator[str]:
    """Logs a stuck/failed agent turn, counts the failure, and ends the turn."""
    state = manager.state
    description = _issue_description(decision, decision_failed)
    thoughts = decision.thoughts if decision else "Failed to get decision thoughts."
    action = decision.action if decision else "None"
    history_summary = await _recent_history_summary(db, game_id)

    failures = AgentService.increment_failure(state)
    AgentService.log_issue(state.session_id, thoughts, action, description, history_summary)
    await db.commit()

    msg = _issue_message(state, description, decision_failed, failures)
    await manager._save_chat_message("system", msg)
    yield _sse("system", {"role": "system", "content": msg})
    yield await _final_event(db, manager)


async def _final_event(db, manager: GameTurnManager) -> str:
    state = manager.state
    final_data = jsonable_encoder(
        {
            "sheet": await AdventureLogic.build_sheet_snapshot(manager.avatar, state, db),
            "entities": await AdventureLogic.build_session_entities(db, state),
            "combat": AdventureLogic.get_combat_snapshot(state),
            "prompt_suggestions": GameTurnManager.extract_prompt_suggestions(
                state.exit_states or {}
            ),
            **manager._build_terminal_flags_payload(),
            "status": "success",
        }
    )
    return _sse("final", final_data)


async def _change_log_events(
    db, manager: GameTurnManager, before: WorldSnapshot | None = None
) -> AsyncGenerator[str]:
    """Posts what the agent's turn changed (items, switches, locks, location) as a system note."""
    if before is None:
        return
    msg = await describe_changes(db, manager.game_id, before)
    if not msg:
        return
    await manager._save_chat_message("system", msg)
    yield _sse("system", {"role": "system", "content": msg})


async def _agent_action_events(
    db, manager: GameTurnManager, decision: Any, before: WorldSnapshot
) -> AsyncGenerator[str]:
    """Announces the agent's decision and plays it as a regular turn."""
    yield _sse("thought", {"content": decision.thoughts})
    await asyncio.sleep(0.5)

    await manager._save_chat_message("player", decision.action)
    yield _sse("player_action", {"content": decision.action})
    yield _sse("status", {"content": f"Agent decides: {decision.action}"})

    AgentService.reset_failures(manager.state)
    if decision.instruction_done:
        # The action finishes the player's instruction; the next decision is the agent's own again.
        AgentService.set_instruction(manager.state, "")
    if getattr(decision, "remember", None) or getattr(decision, "forget", None):
        apply_memory_updates(manager.state, decision.remember, decision.forget)
    await db.commit()

    outcome = await execute_agent_action(manager, decision.action)
    if outcome.turn_command is None:
        # Movement/unlock attempts resolved without a narration turn.
        await db.commit()
        await manager._save_chat_message("system", outcome.message or "")
        yield _sse("system", {"role": "system", "content": outcome.message or ""})
        async for event in _change_log_events(db, manager, before):
            yield event
        yield await _final_event(db, manager)
        return

    try:
        async for chunk in manager.process_turn(outcome.turn_command):
            yield chunk
    except asyncio.CancelledError:
        logger.info("Agent turn stream cancelled during gameplay process_turn.")
        await db.rollback()
        raise

    async for event in _change_log_events(db, manager, before):
        yield event
    async for event in _agent_finish_events(db, manager):
        yield event


async def _agent_dialog_events(
    db,
    manager: GameTurnManager,
    dialog: dict[str, Any],
    before: WorldSnapshot | None = None,
) -> AsyncGenerator[str]:
    """Answers an open choice dialog instead of playing a free-text turn."""
    thoughts, option = await decide_dialog_option(manager, dialog)
    yield _sse("thought", {"content": thoughts})
    answer = choice_text(dialog, option["label"])
    yield _sse("player_action", {"content": f"{CHOICE_MESSAGE_PREFIX} {answer}"})
    AgentService.reset_failures(manager.state)
    try:
        result = await DialogChoiceResolver(manager).resolve(dialog["id"], option["index"], None)
        messages = result["messages"]
    except HTTPException:
        messages = ["Choice failed: Selected option is not available."]
    for msg in messages:
        yield _sse("system", {"role": "system", "content": msg})
    async for event in _change_log_events(db, manager, before):
        yield event
    yield await _final_event(db, manager)
    async for event in _agent_finish_events(db, manager):
        yield event


async def _agent_finish_events(db, manager: GameTurnManager) -> AsyncGenerator[str]:
    """Deactivates the agent once the adventure has been won or lost."""
    flags = manager._build_terminal_flags_payload()
    if not (flags.get("game_over") or flags.get("game_completed")):
        return

    AgentService.set_agent_active(manager.state, False)
    await db.commit()
    outcome = "lost" if flags.get("game_over") else "won"
    msg = f"Play-Agent finished: the adventure was {outcome}. You are back in control."
    await manager._save_chat_message("system", msg)
    yield _sse("system", {"role": "system", "content": msg})
    yield _sse("agent_state", build_agent_snapshot(manager.state, manager.adventure))


async def _user_in_session(db, current_user: User) -> User:
    """The player loaded in the turn's own session, so changes to it (earned awards) persist.

    ``current_user`` belongs to the request's session; the agent turn streams with its own
    session, where changes to a foreign instance would never be committed.
    """
    user = await db.get(User, current_user.id)
    if user is None:
        return current_user
    await apply_global_settings(db, user)
    return user


async def stream_agent_turn(game_id: str, current_user: User) -> AsyncGenerator[str]:
    yield _sse("status", {"content": "Agent is thinking..."})

    async with core_database.AsyncSessionLocal() as db:
        user = await _user_in_session(db, current_user)
        manager = GameTurnManager(db, game_id, user)
        await manager.initialize()
        try:
            before = await take_snapshot(db, game_id, manager.avatar.id)
            dialog = pending_dialog(manager.state.entity_states)
            if dialog is not None:
                async for event in _agent_dialog_events(db, manager, dialog, before):
                    yield event
                return
            decision, decision_failed = await _decide(db, game_id, user, manager)
            if not decision or decision.is_stuck_or_bug:
                events = _agent_issue_events(db, game_id, manager, decision, decision_failed)
            else:
                events = _agent_action_events(db, manager, decision, before)
            async for event in events:
                yield event
        except asyncio.CancelledError:
            logger.info("Agent turn stream cancelled, rolling back db session.")
            await db.rollback()
            raise
