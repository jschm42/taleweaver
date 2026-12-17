"""Travel time of exits: a way between distant places costs in-game ticks.

An exit may carry ``travel_ticks`` / ``travel_minutes`` (``WorldExit.travel_minutes``, None/0 =
no travel time) and a ``travel_label`` ("two days by ship"). Using the exit advances the clock by
that time, right when the player passes it, so the arrival narration already sees the new time.
Travel time replaces the message's narration tick and is not capped by ``max_ticks_per_turn`` /
``max_time_per_turn`` (that cap is for time the Game Master asks for). A paused clock stays put,
like for every tick.

Spec: docs/specs/world_sections.md (6.2).
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.game_clock import (
    MAX_TIME,
    get_elapsed_ticks,
    read_clock,
    set_elapsed_ticks,
)
from backend.engine.time.adapter import format_duration_ticks

MAX_TRAVEL_TICKS = 60 * 24 * 365
MAX_TRAVEL_MINUTES = MAX_TRAVEL_TICKS
MAX_TRAVEL_LABEL_LENGTH = 100


def normalize_travel_ticks(raw: Any) -> Optional[int]:
    """Whole ticks, or None for no travel time (missing, invalid, zero or negative)."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        ticks = int(float(raw))
    except (TypeError, ValueError):
        return None
    return min(ticks, MAX_TRAVEL_TICKS) if ticks > 0 else None


normalize_travel_minutes = normalize_travel_ticks


def normalize_travel_label(raw: Any) -> Optional[str]:
    text = str(raw or "").strip()[:MAX_TRAVEL_LABEL_LENGTH]
    return text or None


def travel_ticks_of(world_exit: Any) -> int:
    if isinstance(world_exit, dict):
        raw = world_exit.get("travel_ticks")
        if raw is None:
            raw = world_exit.get("travel_minutes")
        return normalize_travel_ticks(raw) or 0
    raw = getattr(world_exit, "travel_ticks", None)
    if raw is None:
        raw = getattr(world_exit, "travel_minutes", None)
    return normalize_travel_ticks(raw) or 0


travel_minutes_of = travel_ticks_of


def advance_travel_time(state: Any, ticks: int) -> int:
    """Adds the travel ticks to the session clock; returns the ticks actually added."""
    if ticks <= 0 or read_clock(getattr(state, "entity_states", None)).get("paused"):
        return 0
    before = get_elapsed_ticks(state)
    new_ticks = min(MAX_TIME, before + ticks)
    set_elapsed_ticks(state, new_ticks)
    return new_ticks - before


def format_duration(
    ticks: int,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """``45`` -> ``45 min``, ``480`` -> ``8 h``, or ``1 Hourglass, 30 Grains`` for custom units."""
    return format_duration_ticks(ticks, time_system=time_system, time_config=time_config)


def travel_note(
    world_exit: Any,
    ticks: int,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """The chat line for a journey, e.g. ``The journey (a windy cliff path) takes 2 h 30 min.``"""
    label = normalize_travel_label(getattr(world_exit, "travel_label", None))
    way = f" ({label})" if label else ""
    formatted = format_duration(ticks, time_system=time_system, time_config=time_config)
    return f"The journey{way} takes {formatted}."
