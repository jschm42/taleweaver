"""How long a rest lasts: ``/rest 8h``, ``/rest 1h 30m``, ``/rest until 07:00``, ``/rest until dawn``.

A rest lets the player skip in-game time on purpose, so everything that depends on the clock
(daily routines, opening hours, day phases, time events) can be reached without filler messages.
This module only holds the rules; ``engine/turn/rest_flow.py`` moves the clock.

Spec: docs/specs/resting.md.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.engine.features.rules import is_clock_running
from backend.engine.rules.day_phase import DAWN, DAY, DUSK, NIGHT, phase_starts
from backend.engine.rules.game_clock import read_clock
from backend.engine.time.adapter import (
    DEFAULT_TICKS_PER_DAY,
    DEFAULT_TICKS_PER_HOUR,
    format_duration_ticks,
    parse_to_ticks,
    ticks_per_unit_of,
)
from backend.engine.time.day_clock import DayMoment, has_time_of_day

# The longest rest: one day, or as many primary units in time systems without days.
MAX_REST_UNITS = 24

_UNTIL = "until "
_CLOCK_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
_BARE_NUMBER = re.compile(r"\d+(\.\d+)?")
_LONG_UNITS = re.compile(
    r"(?<=[\d\s])(h|m|d|w|u|t)(?:ours?|rs?|in(?:ute)?s?|ays?|eeks?|nits?|icks?)\b"
)
_NAMED_MINUTES = {"noon": 720, "midnight": 0}
_NAMED_PHASES = {
    "dawn": DAWN,
    "day": DAY,
    "morning": DAY,
    "dusk": DUSK,
    "evening": DUSK,
    "night": NIGHT,
}


def can_rest(adventure: Any, entity_states: Any) -> bool:
    """A rest needs a clock that is on and not paused by a script."""
    return is_clock_running(adventure) and not read_clock(entity_states).get("paused")


def rest_unit_ticks(time_system: str, time_config: Any) -> int:
    """Ticks of one step of the rest dialog: an hour, or one primary unit."""
    if has_time_of_day(time_system):
        return DEFAULT_TICKS_PER_HOUR
    return ticks_per_unit_of(time_system, time_config)


def max_rest_ticks(time_system: str, time_config: Any) -> int:
    return MAX_REST_UNITS * rest_unit_ticks(time_system, time_config)


def _target_minute(text: str, time_config: Any) -> Optional[int]:
    clock = _CLOCK_TIME.fullmatch(text)
    if clock:
        return int(clock[1]) * 60 + int(clock[2])
    if text in _NAMED_MINUTES:
        return _NAMED_MINUTES[text]
    phase = _NAMED_PHASES.get(text)
    return phase_starts(time_config)[phase] if phase else None


def _ticks_until(text: str, moment: Optional[DayMoment], time_config: Any) -> Optional[int]:
    """Ticks to the next time ``text`` comes up; a full day when it is that time right now."""
    target = _target_minute(text, time_config)
    if target is None or moment is None:
        return None
    return (target - moment.minute) % DEFAULT_TICKS_PER_DAY or DEFAULT_TICKS_PER_DAY


def parse_duration(text: str, time_system: str, time_config: Any) -> Optional[int]:
    """Ticks of a plain duration; a bare number counts hours (or primary units)."""
    if _BARE_NUMBER.fullmatch(text):
        return round(float(text) * rest_unit_ticks(time_system, time_config))
    return parse_to_ticks(_LONG_UNITS.sub(r"\1", text), time_system, time_config)


def parse_rest(
    raw: str, moment: Optional[DayMoment], time_system: str, time_config: Any
) -> Optional[int]:
    """Ticks to rest; ``None`` when ``raw`` names no usable time or more than the maximum.

    A bare number counts hours (or primary units): ``/rest 8`` is a night, not eight minutes.
    """
    text = " ".join(str(raw or "").lower().split())
    if text.startswith(_UNTIL):
        return _ticks_until(text[len(_UNTIL) :], moment, time_config)
    ticks = parse_duration(text, time_system, time_config)
    if ticks is None or not 0 < ticks <= max_rest_ticks(time_system, time_config):
        return None
    return ticks


def rest_usage(time_system: str, time_config: Any, span: Optional[tuple[int, int]] = None) -> str:
    """The answer to ``/rest`` with a duration nobody can use or the author does not allow."""
    most = max_rest_ticks(time_system, time_config)
    low, high = span or (1, most)
    longest = format_duration_ticks(high, time_system, time_config)
    if high == most and has_time_of_day(time_system):
        longest = f"{MAX_REST_UNITS} hours"
    amount = f"up to {longest}"
    if low > 1:
        amount = f"{format_duration_ticks(low, time_system, time_config)} to {longest}"
    if not has_time_of_day(time_system):
        return f"How long? Name {amount}, for example /rest 2."
    return (
        f"How long? Name {amount}, for example /rest 2h, /rest 1h 30m, "
        "/rest until 07:00 or /rest until dawn."
    )
