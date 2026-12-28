"""Time windows of the day (``{"from": "08:00", "to": "18:00", "days": ["MON", ...]}``).

A window may cross midnight and then belongs to the day it starts on; equal times mean a full
day. Shared by NPC daily routines and the opening hours of exits.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.engine.time.day_clock import DayMoment

WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
MINUTES_PER_DAY = 1440
_DAY_GROUPS = {
    "WEEKDAYS": WEEKDAYS[:5],
    "WEEKEND": WEEKDAYS[5:],
    "DAILY": WEEKDAYS,
    "ALL": WEEKDAYS,
}
_CLOCK = re.compile(r"^([01]?\d|2[0-4]):([0-5]\d)$")


def parse_clock(raw: Any) -> Optional[int]:
    """``"22:00"`` -> 1320; ``"24:00"`` is midnight. ``None`` for anything else."""
    match = _CLOCK.match(str(raw or "").strip())
    if match is None:
        return None
    total = int(match.group(1)) * 60 + int(match.group(2))
    return None if total > MINUTES_PER_DAY else total % MINUTES_PER_DAY


def format_clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _expand_days(token: str) -> list[str]:
    text = token.strip().upper()
    if text in _DAY_GROUPS:
        return list(_DAY_GROUPS[text])
    first, separator, last = text.partition("-")
    names = [part.strip()[:3] for part in ((first, last) if separator else (first,))]
    if any(name not in WEEKDAYS for name in names):
        return []
    if not separator:
        return names
    start, end = (WEEKDAYS.index(name) for name in names)
    return [WEEKDAYS[(start + step) % 7] for step in range((end - start) % 7 + 1)]


def parse_days(raw: Any) -> list[str]:
    """``"mon-fri"``, ``"weekend"`` or a list of names -> ``["MON", ...]`` in week order.

    An empty list means every day.
    """
    tokens = raw if isinstance(raw, list) else re.split(r"[,\s]+", str(raw or ""))
    found = {day for token in tokens for day in _expand_days(str(token))}
    return [] if len(found) == len(WEEKDAYS) else [day for day in WEEKDAYS if day in found]


def window_bounds(window: dict[str, Any]) -> tuple[int, int]:
    """(start minute, length); equal times mean a full day."""
    start, end = parse_clock(window["from"]) or 0, parse_clock(window["to"]) or 0
    return start, (end - start) % MINUTES_PER_DAY or MINUTES_PER_DAY


def runs_on_day(window: dict[str, Any], moment: DayMoment, day: int) -> bool:
    days = window.get("days")
    if not days:
        return True
    weekday = moment.weekday_of(day)
    return weekday is not None and WEEKDAYS[weekday] in days


def is_window_open(window: dict[str, Any], moment: DayMoment) -> bool:
    start, length = window_bounds(window)
    return any(
        runs_on_day(window, moment, day)
        and 0 <= moment.absolute - (day * MINUTES_PER_DAY + start) < length
        for day in (moment.day, moment.day - 1)
    )
