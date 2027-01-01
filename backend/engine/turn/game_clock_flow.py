"""Turn-side driver of the in-game clock (see ``engine/rules/game_clock.py``).

- ``tick_after_narration``: one narration tick per player message whose processing ran a Pass 2
  narration (``manager.clock_tick_pending``), then due time events.
- ``run_due_time_events``: fires due ``on_time_reached`` scripts and ``tw.time`` timers. Also
  used after debug time commands and ``/script`` so a changed clock reacts at once.

Time event handlers may change the time or register timers again; the events are therefore
collected in a few rounds, at most ``MAX_EVENT_ROUNDS``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.rules.game_clock import (
    collect_due_events,
    get_elapsed_ticks,
    narration_tick,
    read_clock,
    set_elapsed_ticks,
    time_event_payload,
    write_clock,
)
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.scripting.context import ScriptMessage
from backend.engine.scripting.runner import SCRIPT_ERROR_PREFIX
from backend.engine.turn.npc_pool_flow import settle_npc_pool
from backend.engine.turn.npc_routine_flow import settle_routines
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.status_effect_flow import process_due_clock_status_effects
from backend.engine.turn.turn_pass_flow import sse_role_message

logger = logging.getLogger(__name__)

MAX_EVENT_ROUNDS = 5


def _store_clock(manager: Any, states: dict[str, Any], clock: dict[str, Any]) -> None:
    write_clock(states, clock)
    manager.state.entity_states = states
    if hasattr(manager.state, "_sa_instance_state"):
        flag_modified(manager.state, "entity_states")


def _time_settings(manager: Any) -> tuple[str, dict[str, Any]]:
    state = manager.state
    adv = getattr(manager, "adventure", None)
    system = str(
        getattr(state, "time_system", None) or getattr(adv, "time_system", None) or "calendar"
    )
    cfg = getattr(state, "time_config", None) or getattr(adv, "time_config", None) or {}
    return system, cfg if isinstance(cfg, dict) else {}


def _take_due_events(manager: Any, scripts: list[Any]) -> list[dict[str, Any]]:
    states = dict(manager.state.entity_states or {})
    clock = read_clock(states)
    time_system, time_config = _time_settings(manager)
    events = collect_due_events(
        get_elapsed_ticks(manager.state),
        clock,
        scripts,
        time_system=time_system,
        time_config=time_config,
    )
    # Also stores re-armed on_time_reached scripts when nothing is due.
    _store_clock(manager, states, clock)
    return events


def next_time_event(manager: Any, until: int) -> int | None:
    """When the first script or timer up to ``until`` is due; marks nothing as fired."""
    time_system, time_config = _time_settings(manager)
    events = collect_due_events(
        until,
        read_clock(manager.state.entity_states),
        manager._get_script_runner().scripts,
        time_system=time_system,
        time_config=time_config,
    )
    return int(events[0]["at"]) if events else None


async def _missing_handler_note(manager: Any, handler: str, timer_id: Any) -> list[Any]:
    note = (
        f"{SCRIPT_ERROR_PREFIX} in 'timer_{timer_id}': the time handler '{handler}' is not "
        "defined in the adventure's init_script, so this time event has no effect."
    )
    await manager._save_chat_message("system", note)
    return [ScriptMessage(note, role="system")]


def _handler_call(handler: Any, name: str) -> str:
    takes_event = int(getattr(handler, "param_count", 1) or 0) > 0
    return f"{name}(time_event)" if takes_event else f"{name}()"


async def _run_event(manager: Any, runner: Any, event: dict[str, Any]) -> list[Any]:
    context = await manager._build_script_context()
    payload = time_event_payload(event, get_elapsed_ticks(manager.state))
    if event["kind"] == "script":
        runner.run_script(event["script"], context, {"time_event": payload})
    else:
        name = str(event["timer"].get("handler") or "")
        definitions: dict[str, Any] = {}
        runner.load_init_definitions(definitions)
        handler = definitions.get(name)
        if not callable(handler):
            return await _missing_handler_note(manager, name, event.get("id"))
        scope = {"tw": context, "game": context, "time_event": payload}
        runner.execute_code(_handler_call(handler, name), scope, script_id=f"timer_{event['id']}")
    messages = await manager._apply_script_changeset(context.changeset)
    if context.is_debug_enabled:
        debug = f"[DEBUG: Time event] {event['kind']} '{event.get('id')}' at {event['at']} min"
        await manager._save_chat_message("system", debug)
    return messages


async def run_due_time_events(
    manager: Any,
    *,
    is_travel_jump: bool = False,
) -> list[Any]:
    """Fires due time events and status-effect ticks chronologically. May raise GameOverError."""
    messages: list[Any] = []
    for _ in range(MAX_EVENT_ROUNDS):
        runner = manager._get_script_runner()
        events = _take_due_events(manager, runner.scripts)
        round_start = len(messages)
        for event in events:
            messages.extend(
                await process_due_clock_status_effects(
                    manager,
                    up_to_tick=event.get("at"),
                    is_travel_jump=is_travel_jump,
                )
            )
            messages.extend(await _run_event(manager, runner, event))
        messages.extend(
            await process_due_clock_status_effects(
                manager,
                up_to_tick=get_elapsed_ticks(manager.state),
                is_travel_jump=is_travel_jump,
            )
        )
        if not events and len(messages) == round_start:
            break
    # Returns first, so an NPC that is back joins its daily routine in the same step.
    await settle_npc_pool(manager)
    await settle_routines(manager)
    return messages


def apply_narration_tick(manager: Any) -> int:
    """Advances the clock by one narration tick; returns the elapsed ticks."""
    states = dict(manager.state.entity_states or {})
    clock = read_clock(states)
    new_ticks, elapsed = narration_tick(get_elapsed_ticks(manager.state), clock, manager.adventure)
    set_elapsed_ticks(manager.state, new_ticks)
    _store_clock(manager, states, clock)
    return elapsed


async def stream_time_events(
    manager: Any,
    game_event: Any = None,
    *,
    is_travel_jump: bool = False,
) -> AsyncGenerator[str]:
    """Fires due time events and streams their messages; a game over ends the session."""
    try:
        for message in await run_due_time_events(manager, is_travel_jump=is_travel_jump):
            yield sse_role_message(message)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)


async def tick_after_narration(manager: Any, game_event: Any = None) -> AsyncGenerator[str]:
    """The player message's narration tick plus its time events (once per player message).

    A journey through an exit with travel time already moved the clock and replaces the tick
    (``travel_flow.apply_exit_travel``); only its time events are left to fire here.
    """
    tick = bool(getattr(manager, "clock_tick_pending", False))
    travelled = bool(getattr(manager, "travel_events_pending", False))
    if not (tick or travelled):
        return
    manager.clock_tick_pending = False
    manager.travel_events_pending = False
    if tick:
        apply_narration_tick(manager)
    async for event in stream_time_events(manager, game_event, is_travel_jump=travelled):
        yield event
