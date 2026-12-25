"""The day and minute of the in-game calendar, for rules that depend on the time of day.

Only the ``calendar`` time system has days. A weekday is only known when the adventure (or the
Game Master, by moving the start date) names a real date; "Day 3" has none.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

from backend.engine.time.adapter import (
    DEFAULT_START_MINUTES_OF_DAY,
    DEFAULT_TICKS_PER_DAY,
    initial_ticks_of,
)

logger = logging.getLogger(__name__)

CALENDAR = "calendar"
_DATE_KEYS = ("start_datetime", "start_date", "start_year_override")


@dataclass(frozen=True)
class DayMoment:
    """A point in calendar time: running day number, minute of the day, weekday (Monday = 0)."""

    day: int
    minute: int
    weekday: Optional[int] = None

    @property
    def absolute(self) -> int:
        """Minutes since day 0; comparable between moments of the same session."""
        return self.day * DEFAULT_TICKS_PER_DAY + self.minute

    def weekday_of(self, day: int) -> Optional[int]:
        return None if self.weekday is None else (self.weekday + day - self.day) % 7


def has_calendar_date(time_config: Any) -> bool:
    """True when the start of the adventure is a real date, so weekdays are known."""
    config = time_config if isinstance(time_config, dict) else {}
    return any(config.get(key) for key in _DATE_KEYS)


def _parse_datetime(raw: Any) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    except ValueError:
        logger.debug("Ignoring malformed start_datetime %r", raw)
        return None


def _start_minute(config: dict[str, Any]) -> int:
    try:
        hour, minute = map(int, str(config.get("start_time") or "").split(":"))
    except ValueError:
        return DEFAULT_START_MINUTES_OF_DAY
    return hour * 60 + minute


def day_moment(
    elapsed_ticks: int,
    time_system: str = CALENDAR,
    time_config: Optional[dict[str, Any]] = None,
    start_datetime: Any = None,
) -> Optional[DayMoment]:
    """The calendar moment after ``elapsed_ticks``; ``None`` in time systems without days.

    ``start_datetime`` is the session's resolved start (``SessionState.start_datetime``).
    """
    if str(time_system or CALENDAR) != CALENDAR:
        return None
    config = time_config if isinstance(time_config, dict) else {}
    minutes = int(elapsed_ticks or 0) + initial_ticks_of(CALENDAR, config)
    start = _parse_datetime(start_datetime) or _parse_datetime(config.get("start_datetime"))
    if start is None:
        day, minute = divmod(_start_minute(config) + minutes, DEFAULT_TICKS_PER_DAY)
        return DayMoment(day, minute)
    try:
        now = start + timedelta(minutes=minutes)
    except OverflowError:
        return None
    weekday = now.weekday() if has_calendar_date(config) else None
    return DayMoment(now.toordinal(), now.hour * 60 + now.minute, weekday)
