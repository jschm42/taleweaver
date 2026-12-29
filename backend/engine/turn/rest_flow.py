"""``/rest <duration>``: the protagonist rests or waits and the clock jumps forward.

``rest_for`` is the whole mechanic and takes ticks, so anything that lets the hero rest (today
the command, later items such as a bed or a campfire) can call it. The rest goes from time event
to time event: due scripts, timers and status effects run at (about) their own time, and one that
needs the player (a choice, a fight, a move to another place, the end of the story) ends the rest
there. One narration follows, with the characters where their routines put them by then. The rest
replaces the message's narration tick.

Bare ``/rest`` is not handled here: it stays the short rest the Game Master judges.

Spec: docs/specs/resting.md.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

from backend.engine.rules.game_clock import (
    MAX_TIME,
    get_elapsed_ticks,
    read_clock,
    session_moment,
    session_time_config,
    session_time_system,
    set_elapsed_ticks,
)
from backend.engine.rules.rest_time import can_rest, parse_rest, rest_usage
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.time.adapter import format_duration_ticks
from backend.engine.turn.game_clock_flow import next_time_event, run_due_time_events
from backend.engine.turn.npc_routine_flow import forget_routine_scene
from backend.engine.turn.open_turn import close_open_turn
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.turn_pass_flow import sse_role_message

logger = logging.getLogger(__name__)

REST_COMMAND = "/rest"
# A rest is cut into at most this many parts, so a timer that fires every minute cannot run
# hundreds of times in one night.
MAX_REST_PARTS = 24

NO_CLOCK = (
    "Time cannot be skipped here right now. Type /rest without a duration to take a short rest."
)
NOT_NARRATED = "The time has passed, but the Game Master could not describe it. Just play on."
OPEN_CHOICE = "Answer the open choice first."


@dataclass
class _Rest:
    wanted: int
    passed: int = 0
    interrupted: bool = False


def is_rest_command(user_msg: str) -> bool:
    """True for ``/rest`` with a duration; the bare command is the Game Master's short rest."""
    command, _, duration = (user_msg or "").strip().partition(" ")
    return command.lower() == REST_COMMAND and bool(duration.strip())


def _needs_player(manager: Any, scene_id: Any) -> bool:
    state = manager.state
    return bool(
        pending_dialog(state.entity_states)
        or manager._has_combat_phase()
        or manager._is_input_locked()
        or state.current_scene_id != scene_id
    )


def _next_part(manager: Any, rest: _Rest) -> int:
    """Ticks to the next time event, at least one part, at most what is left."""
    now, left = get_elapsed_ticks(manager.state), rest.wanted - rest.passed
    due_at = next_time_event(manager, now + left)
    if due_at is None:
        return left
    return min(left, max(due_at - now, -(-rest.wanted // MAX_REST_PARTS)))


async def _pass_part(manager: Any, rest: _Rest) -> list[Any]:
    """Moves the clock by one part and runs what came due; ends the rest when it is disturbed."""
    scene_id, part = manager.state.current_scene_id, _next_part(manager, rest)
    set_elapsed_ticks(manager.state, min(MAX_TIME, get_elapsed_ticks(manager.state) + part))
    rest.passed += part
    try:
        messages = await run_due_time_events(manager, is_travel_jump=True)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, None)
        rest.interrupted = True
        return []
    clock_stopped = bool(read_clock(manager.state.entity_states).get("paused"))
    rest.interrupted = clock_stopped or _needs_player(manager, scene_id)
    return messages


def _duration(manager: Any, ticks: int) -> str:
    state, adventure = manager.state, manager.adventure
    return format_duration_ticks(
        ticks, session_time_system(state, adventure), session_time_config(state, adventure)
    )


def _summary(manager: Any, rest: _Rest) -> str:
    passed = _duration(manager, rest.passed)
    if rest.interrupted:
        return f"You rest for {passed}, then something interrupts you."
    return f"You rest for {passed}."


def _narration_prompt(manager: Any, rest: _Rest) -> str:
    passed = _duration(manager, rest.passed)
    ending = (
        "Then something interrupted the rest: lead up to that moment and stop there."
        if rest.interrupted
        else "Nothing disturbed the rest."
    )
    return (
        f"[REST] The player rested or waited here for {passed}; CURRENT STATE already shows the "
        f"time after it. {ending} Tell the passing time in one or two sentences, in a way that "
        "fits the place and the hour (sleeping, dozing, sitting it out), then describe what is "
        "different now: light, sounds, who is here and who is not. The player character stays in "
        "this place. Do not summarize earlier events and do not let more time pass."
    )


async def _system(manager: Any, content: str) -> str:
    await manager._save_chat_message("system", content)
    return f"event: system\ndata: {json.dumps({'role': 'system', 'content': content})}\n\n"


async def _describe(manager: Any, prompt: str, language: str | None) -> AsyncGenerator[str]:
    """Like an arrival: the Game Master describes the scene, moves nobody and leaves the clock."""
    manager.arrival_narration = True
    manager.clock_settled = True
    try:
        async for chunk in manager._run_llm_cycle(prompt, False, language=language):
            if chunk.startswith("event: error"):
                raise RuntimeError(chunk)
            yield chunk
    finally:
        manager.arrival_narration = False
        manager.clock_settled = False


async def _narrate(manager: Any, prompt: str, language: str | None) -> AsyncGenerator[str]:
    """Narrates the time after the rest.

    That time already passed, so a failed narration is no turn error: its retry button would send
    the command, and with it the time skip, a second time.
    """
    try:
        async for chunk in _describe(manager, prompt, language):
            yield chunk
    except Exception:
        logger.exception("[Rest] The narration after a rest failed")
        # The rest itself is over: the same command later is a new rest, not a retry.
        close_open_turn(manager.state)
        yield await _system(manager, NOT_NARRATED)
        await manager.db.commit()
        yield await manager._command_final_event()


async def rest_for(manager: Any, ticks: int, language: str | None = None) -> AsyncGenerator[str]:
    """Lets ``ticks`` pass in the current scene, then narrates the moment after it."""
    rest = _Rest(wanted=ticks)
    status = {"content": "Time passes..."}
    yield f"event: status\ndata: {json.dumps(status)}\n\n"
    manager.clock_tick_pending = False
    while rest.passed < rest.wanted and not rest.interrupted:
        for message in await _pass_part(manager, rest):
            yield sse_role_message(message)
    forget_routine_scene(manager.state)
    yield await _system(manager, _summary(manager, rest))
    await manager.db.commit()
    if manager._is_input_locked() or manager._has_combat_phase():
        yield await manager._command_final_event()
        return
    async for chunk in _narrate(manager, _narration_prompt(manager, rest), language):
        yield chunk


def _refusal(manager: Any) -> str:
    if pending_dialog(manager.state.entity_states):
        return OPEN_CHOICE
    return "" if can_rest(manager.adventure, manager.state.entity_states) else NO_CLOCK


async def handle_rest(
    manager: Any, user_msg: str, language: str | None = None
) -> AsyncGenerator[str]:
    """Runs ``/rest <duration>``: checks, lets the time pass, then narrates."""
    state, adventure = manager.state, manager.adventure
    time_system = session_time_system(state, adventure)
    time_config = session_time_config(state, adventure)
    duration = user_msg.strip()[len(REST_COMMAND) :]
    refusal = _refusal(manager)
    ticks = parse_rest(duration, session_moment(state, adventure), time_system, time_config)
    if refusal or ticks is None:
        yield await _system(manager, refusal or rest_usage(time_system, time_config))
        await manager.db.commit()
        yield await manager._command_final_event()
        return
    await manager._save_chat_message("user", user_msg.strip())
    async for chunk in rest_for(manager, ticks, language):
        yield chunk
