"""``/rest <duration>``: the protagonist rests or waits and the clock jumps forward.

``rest_for`` is the whole mechanic and takes ticks, so anything that lets the hero rest (the
command here, items in ``time_skip_flow.py``) can call it; negative ticks turn the clock back
(``rules/clock_rewind.py``). The rest goes from time event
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
from typing import Any, Optional

from backend.engine.rules.clock_rewind import rewind_session
from backend.engine.rules.game_clock import (
    MAX_TIME,
    get_elapsed_ticks,
    read_clock,
    session_moment,
    session_time_config,
    session_time_system,
    set_elapsed_ticks,
)
from backend.engine.rules.rest_time import parse_rest, rest_usage
from backend.engine.rules.resting import (
    can_use_rest_command,
    command_range,
    rest_settings,
    session_skip_clock,
)
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.time.adapter import format_duration_ticks
from backend.engine.turn.game_clock_flow import next_time_event, run_due_time_events
from backend.engine.turn.npc_pool_flow import forget_pool_scene
from backend.engine.turn.npc_routine_flow import forget_routine_scene
from backend.engine.turn.open_turn import close_open_turn
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.rest_effects import (
    change_status_effects,
    effects_of,
    recover,
    recovery_text,
    run_on_rest_scripts,
    run_recovery_triggers,
)
from backend.engine.turn.rest_scene import rest_event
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
NO_REST_COMMAND = (
    "You cannot simply rest anywhere in this adventure. Look for a place or a thing to rest with."
)


@dataclass(frozen=True)
class RestSource:
    """The item behind a rest; ``effects`` is ``None`` when it uses the adventure's."""

    item_id: str
    name: str
    label: Optional[str] = None
    effects: Optional[dict[str, Any]] = None


@dataclass
class _Rest:
    wanted: int
    source: Optional[RestSource] = None
    is_rewind: bool = False
    passed: int = 0
    interrupted: bool = False
    # The story ended or the hero fell: nothing else of the rest happens.
    defeated: bool = False


def is_rest_command(user_msg: str) -> bool:
    """True for ``/rest`` with a duration; the bare command is the Game Master's short rest."""
    command, _, duration = (user_msg or "").strip().partition(" ")
    return command.lower() == REST_COMMAND and bool(duration.strip())


def takes_rest_turn(manager: Any, user_msg: str) -> bool:
    """Whether :func:`handle_rest` answers: a rest with a duration, or a forbidden short one."""
    if is_rest_command(user_msg):
        return True
    return (user_msg or "").strip().lower() == REST_COMMAND and rest_command_blocked(manager)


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


async def _fall(manager: Any, rest: _Rest, error: GameOverError) -> list[Any]:
    await end_or_respawn(manager, error, None)
    rest.interrupted = rest.defeated = True
    return []


async def _turn_back(manager: Any, rest: _Rest) -> list[Any]:
    """Sets the clock back in one step; the place follows (routines, opening hours, light)."""
    rest.passed = rewind_session(manager.state, manager.avatar, rest.wanted)
    try:
        return await run_due_time_events(manager, is_travel_jump=True)
    except GameOverError as goe:
        return await _fall(manager, rest, goe)


async def _pass_part(manager: Any, rest: _Rest) -> list[Any]:
    """Moves the clock by one part and runs what came due; ends the rest when it is disturbed."""
    scene_id, part = manager.state.current_scene_id, _next_part(manager, rest)
    set_elapsed_ticks(manager.state, min(MAX_TIME, get_elapsed_ticks(manager.state) + part))
    rest.passed += part
    try:
        messages = await run_due_time_events(manager, is_travel_jump=True)
    except GameOverError as goe:
        return await _fall(manager, rest, goe)
    clock_stopped = bool(read_clock(manager.state.entity_states).get("paused"))
    rest.interrupted = clock_stopped or _needs_player(manager, scene_id)
    return messages


def _duration(manager: Any, ticks: int) -> str:
    state, adventure = manager.state, manager.adventure
    return format_duration_ticks(
        ticks, session_time_system(state, adventure), session_time_config(state, adventure)
    )


def _summary(manager: Any, rest: _Rest, recovered: str = "") -> str:
    passed = _duration(manager, rest.passed)
    if rest.is_rewind:
        return f"{rest.source.name if rest.source else 'Time'}: time turns back by {passed}."
    text = f"{rest.source.name}: {passed} pass" if rest.source else f"You rest for {passed}"
    if rest.interrupted:
        text += ", then something interrupts you"
    return f"{text}. {recovered}".strip()


def _what_happened(manager: Any, rest: _Rest) -> str:
    passed = _duration(manager, rest.passed)
    source = rest.source
    if source is None:
        return f"The player rested or waited here for {passed}"
    chosen = f' and chose "{source.label}"' if source.label else ""
    how = f"which turned time back by {passed}" if rest.is_rewind else f"and {passed} passed"
    return f"The player used {source.name}{chosen}, {how}"


def _rewind_prompt(manager: Any, rest: _Rest) -> str:
    return (
        f"[REST] {_what_happened(manager, rest)}; CURRENT STATE already shows the earlier time. "
        "Only the hour changed: everything the player did, carries, changed and knows remains. "
        "Tell in one or two sentences how time runs backwards, then describe what is different "
        "now: light, sounds, who is here and who is not. Do not replay or undo earlier events."
    )


def _narration_prompt(manager: Any, rest: _Rest, scene_id: Any) -> str:
    if rest.is_rewind:
        return _rewind_prompt(manager, rest)
    ending = (
        "Then something interrupted the rest: lead up to that moment and stop there."
        if rest.interrupted
        else "Nothing disturbed the rest."
    )
    place = (
        "The player character stays in this place."
        if manager.state.current_scene_id == scene_id
        else "The player character finds themselves in the place CURRENT STATE names, not where "
        "the rest began."
    )
    return (
        f"[REST] {_what_happened(manager, rest)}; CURRENT STATE already shows the "
        f"time after it. {ending} Tell the passing time in one or two sentences, in a way that "
        "fits the place and the hour (sleeping, dozing, sitting it out), then describe what is "
        f"different now: light, sounds, who is here and who is not. {place} "
        "Do not summarize earlier events and do not let more time pass."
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


async def _finish(manager: Any, rest: _Rest) -> AsyncGenerator[str]:
    """Recovery, the summary line, then what status effects and ``on_rest`` scripts say."""
    if rest.defeated:
        yield await _system(manager, _summary(manager, rest))
        return
    effects, old_hp = effects_of(manager, rest), int(manager.avatar.hp or 0)
    gained = recover(manager, rest, effects)
    yield await _system(manager, _summary(manager, rest, recovery_text(gained)))
    try:
        messages = [
            *await run_recovery_triggers(manager, old_hp),
            *await change_status_effects(manager, rest, effects),
            *await run_on_rest_scripts(manager, rest),
        ]
    except GameOverError as goe:
        messages = await _fall(manager, rest, goe)
    for message in messages:
        yield sse_role_message(message)


async def rest_for(
    manager: Any,
    ticks: int,
    language: str | None = None,
    source: Optional[RestSource] = None,
) -> AsyncGenerator[str]:
    """Lets ``ticks`` pass in the current scene (negative: turns them back), then narrates."""
    rest = _Rest(wanted=abs(ticks), source=source, is_rewind=ticks < 0)
    scene_id = manager.state.current_scene_id
    started = session_moment(manager.state, manager.adventure)
    status = {"content": "Time turns back..." if rest.is_rewind else "Time passes..."}
    yield f"event: status\ndata: {json.dumps(status)}\n\n"
    manager.clock_tick_pending = False
    if rest.is_rewind:
        for message in await _turn_back(manager, rest):
            yield sse_role_message(message)
    while not rest.is_rewind and rest.passed < rest.wanted and not rest.interrupted:
        for message in await _pass_part(manager, rest):
            yield sse_role_message(message)
    yield rest_event(manager, rest, started, _duration(manager, rest.passed))
    forget_routine_scene(manager.state)
    forget_pool_scene(manager.state)
    async for chunk in _finish(manager, rest):
        yield chunk
    await manager.db.commit()
    if manager._is_input_locked() or manager._has_combat_phase():
        yield await manager._command_final_event()
        return
    async for chunk in _narrate(manager, _narration_prompt(manager, rest, scene_id), language):
        yield chunk


async def refuse(manager: Any, text: str) -> AsyncGenerator[str]:
    """Answers a rest that does not happen."""
    yield await _system(manager, text)
    await manager.db.commit()
    yield await manager._command_final_event()


def rest_command_blocked(manager: Any) -> bool:
    """The author allows no ``/rest`` (bare or with a duration) in this adventure."""
    settings = rest_settings(session_time_config(manager.state, manager.adventure))
    return not (settings.enabled and settings.command_enabled)


def _refusal(manager: Any) -> str:
    if rest_command_blocked(manager):
        return NO_REST_COMMAND
    if pending_dialog(manager.state.entity_states):
        return OPEN_CHOICE
    return "" if can_use_rest_command(manager.adventure, manager.state) else NO_CLOCK


async def handle_rest(
    manager: Any, user_msg: str, language: str | None = None
) -> AsyncGenerator[str]:
    """Runs ``/rest <duration>``: checks, lets the time pass, then narrates."""
    clock = session_skip_clock(manager.state, manager.adventure)
    low, high = command_range(rest_settings(clock.time_config), clock)
    duration = user_msg.strip()[len(REST_COMMAND) :]
    refusal = _refusal(manager)
    ticks = parse_rest(duration, clock.moment, clock.time_system, clock.time_config)
    if refusal or ticks is None or not low <= ticks <= high:
        usage = rest_usage(clock.time_system, clock.time_config, (low, high))
        async for chunk in refuse(manager, refusal or usage):
            yield chunk
        return
    await manager._save_chat_message("user", user_msg.strip())
    async for chunk in rest_for(manager, ticks, language):
        yield chunk
