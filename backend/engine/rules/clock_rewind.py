"""Turning the in-game clock back: only the time changes, not what happened.

Story, inventory and world stay as they are. What is bound to the clock follows it: repeating
timers strike again in the hours that come once more, a status effect keeps the time it had left,
and ``on_time_reached`` scripts re-arm by themselves (``game_clock.collect_due_events``).

Spec: docs/specs/resting.md.
"""

from __future__ import annotations

from typing import Any

from backend.engine.rules.game_clock import (
    get_elapsed_ticks,
    read_clock,
    set_elapsed_ticks,
    write_clock,
)

_EFFECT_TIMES = ("applied_at_tick", "next_tick_at", "expires_at_tick")


def _earlier_timer(timer: dict[str, Any], now: int) -> dict[str, Any]:
    """A repeating timer moved back by whole periods to its next time after ``now``."""
    every = int(timer.get("every") or 0)
    ahead = int(timer.get("at") or 0) - now
    if every <= 0 or ahead <= every:
        return timer
    return {**timer, "at": now + ((ahead - 1) % every + 1)}


def _earlier_effect(entry: Any, ticks: int) -> Any:
    if not isinstance(entry, dict):
        return entry
    moved = {key: entry[key] - ticks for key in _EFFECT_TIMES if isinstance(entry.get(key), int)}
    return {**entry, **moved}


def earlier_effects(effects: Any, ticks: int) -> list[Any]:
    """Status effects with the time they have left unchanged after going back ``ticks``."""
    return [_earlier_effect(entry, ticks) for entry in (effects or [])]


def _earlier_entity(entry: Any, ticks: int) -> Any:
    if not isinstance(entry, dict) or not isinstance(entry.get("status_effects"), list):
        return entry
    return {**entry, "status_effects": earlier_effects(entry["status_effects"], ticks)}


def rewind_session(state: Any, avatar: Any, ticks: int) -> int:
    """Turns the clock back by at most ``ticks``; the story's start is the limit.

    Returns the ticks it really went back.
    """
    now = get_elapsed_ticks(state)
    back = min(now, max(0, ticks))
    if not back:
        return 0
    states = {
        key: _earlier_entity(entry, back) for key, entry in (state.entity_states or {}).items()
    }
    clock = read_clock(states)
    clock["timers"] = [_earlier_timer(timer, now - back) for timer in clock["timers"]]
    write_clock(states, clock)
    state.entity_states = states
    avatar.status_effects = earlier_effects(avatar.status_effects, back)
    set_elapsed_ticks(state, now - back)
    return back
