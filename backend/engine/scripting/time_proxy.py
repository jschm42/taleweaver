"""``tw.time``: reads and changes the in-game clock from scripts.

Every change is recorded as an ordered operation in ``changeset.clock_ops`` (replayed by the
changeset appliers, see ``engine/rules/game_clock.py``) and mirrored on a local copy, so a script
reads its own changes back immediately (``tw.time.advance(30); tw.time.elapsed_ticks``).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import uuid4

from backend.engine.rules.game_clock import (
    MAX_TIMERS,
    apply_clock_ops,
    is_json_safe,
    read_clock,
)
from backend.engine.scripting.dialog import handler_name
from backend.engine.time.adapter import (
    format_duration_ticks,
    format_ticks,
    initial_ticks_of,
    parse_to_ticks,
    to_units,
)
from backend.engine.time.day_clock import DayMoment, day_moment

_DEFAULT_START_TIME = 8 * 60


def default_clock_view(minutes: int = 0) -> dict[str, Any]:
    ticks = int(minutes or 0)
    return {
        "elapsed_ticks": ticks,
        "minutes": ticks,
        "clock": read_clock({}),
        "default_ticks_per_turn": 5,
        "default_minutes_per_tick": 5,
        "default_gm_time_control": True,
        "time_system": "calendar",
        "time_config": {},
    }


def _start_of_day(time_config: dict[str, Any]) -> int:
    try:
        hours, mins = map(int, str(time_config.get("start_time") or "08:00").split(":"))
    except (TypeError, ValueError):
        return _DEFAULT_START_TIME
    return hours * 60 + mins


class TimeProxy:
    """Safe proxy exposed to scripts as ``tw.time``."""

    def __init__(self, changeset: Any, view: Optional[dict[str, Any]], context: Any = None):
        view = view or default_clock_view()
        self._changeset = changeset
        self._context = context
        raw_ticks = view.get("elapsed_ticks")
        if raw_ticks is None:
            raw_ticks = view.get("minutes")
        self._ticks = int(raw_ticks or 0)
        self._clock = read_clock({"__game_clock__": view.get("clock") or {}})
        raw_step = view.get("default_ticks_per_turn")
        if raw_step is None:
            raw_step = view.get("default_minutes_per_tick", 5)
        self._default_tick = int(raw_step)
        self._default_gm = bool(view.get("default_gm_time_control", True))
        self._time_system = str(view.get("time_system") or "calendar")
        self._time_config = dict(view.get("time_config") or {})
        self._start_datetime = view.get("start_datetime")

    # --- recording -----------------------------------------------------------------------

    def _record(self, op: dict[str, Any]) -> None:
        self._changeset.clock_ops.append(op)
        self._ticks, self._clock = apply_clock_ops(self._ticks, self._clock, [op])

    def _debug(self, message: str) -> None:
        if self._context is not None:
            self._context.debug(message)

    def _amount(self, value: Any, api: str) -> Optional[int]:
        ticks = parse_to_ticks(value, time_system=self._time_system, time_config=self._time_config)
        if ticks is None:
            self._debug(
                f"{api} ignored: '{value}' is not a time amount (e.g. 30, '1h 30m', '5t', '2u')."
            )
        return ticks

    # --- reading -------------------------------------------------------------------------

    @property
    def elapsed_ticks(self) -> int:
        """Canonical atomic elapsed time ticks since the adventure started."""
        return self._ticks

    @property
    def now(self) -> int:
        """Alias for ``elapsed_ticks`` (elapsed minutes in calendar/relative modes)."""
        return self._ticks

    @property
    def minutes(self) -> int:
        """Alias for ``elapsed_ticks``."""
        return self._ticks

    @property
    def turn_count(self) -> int:
        """How many narration ticks (turns) advanced the clock so far."""
        return int(self._clock.get("ticks") or 0)

    @property
    def ticks(self) -> int:
        """Deprecated alias for ``turn_count`` (number of narration turns, not time ticks)."""
        return self.turn_count

    @property
    def is_paused(self) -> bool:
        return bool(self._clock.get("paused"))

    @property
    def ticks_per_turn(self) -> int:
        override = self._clock.get("minutes_per_tick")
        return self._default_tick if override is None else int(override)

    @property
    def default_ticks_per_turn(self) -> int:
        return self._default_tick

    @property
    def minutes_per_tick(self) -> int:
        return self.ticks_per_turn

    @property
    def default_minutes_per_tick(self) -> int:
        return self._default_tick

    @property
    def gm_can_change_time(self) -> bool:
        if self.is_paused:
            return False
        override = self._clock.get("gm_time_control")
        return self._default_gm if override is None else bool(override)

    def _clock_of_day(self) -> tuple[int, int, int]:
        """(day number, hour, minute) of the current time."""
        effective_ticks = self._ticks + initial_ticks_of(self._time_system, self._time_config)
        start = self._time_config.get("start_datetime")
        if start:
            try:
                begin = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
                current = begin + timedelta(minutes=effective_ticks)
                return (current - begin).days + 1, current.hour, current.minute
            except (TypeError, ValueError, OverflowError):
                pass
        try:
            first_day = int(self._time_config.get("initial_day", 1))
        except (TypeError, ValueError):
            first_day = 1
        total = _start_of_day(self._time_config) + effective_ticks
        return first_day + total // 1440, (total % 1440) // 60, total % 60

    def _day_moment(self) -> Optional[DayMoment]:
        """The calendar moment daily routines use; None in time systems without days."""
        return day_moment(self._ticks, self._time_system, self._time_config, self._start_datetime)

    @property
    def day(self) -> int:
        return self._clock_of_day()[0]

    @property
    def hour(self) -> int:
        return self._clock_of_day()[1]

    @property
    def minute(self) -> int:
        return self._clock_of_day()[2]

    def format(self) -> str:
        """The current time as the player sees it (e.g. 'Day 2, 14:30' or '1 Hourglass, 30 Grains')."""
        return format_ticks(
            self._ticks, time_system=self._time_system, time_config=self._time_config
        )

    def format_ticks(self, ticks: int | float) -> str:
        """Formats an elapsed tick value using this adventure's time system and config."""
        return format_ticks(ticks, time_system=self._time_system, time_config=self._time_config)

    def format_duration(self, ticks: int | float) -> str:
        """Formats a tick duration using this adventure's time system and config."""
        return format_duration_ticks(
            ticks, time_system=self._time_system, time_config=self._time_config
        )

    def to_units(self, ticks: Optional[int | float] = None) -> float:
        """Converts ticks (default: current elapsed_ticks) to primary units."""
        value = self._ticks if ticks is None else ticks
        return to_units(value, time_system=self._time_system, time_config=self._time_config)

    def parse(self, value: Any) -> Optional[int]:
        """Converts '1h 30m', '2d', '1:30', '5t', '2u' or 90 to ticks; None when invalid."""
        return parse_to_ticks(value, time_system=self._time_system, time_config=self._time_config)

    # --- changing the time ---------------------------------------------------------------

    def set(self, value: Any) -> None:
        ticks = self._amount(value, "tw.time.set")
        if ticks is not None:
            self._record({"op": "set", "ticks": ticks})

    def advance(self, value: Any) -> None:
        ticks = self._amount(value, "tw.time.advance")
        if ticks is not None:
            self._record({"op": "advance", "ticks": ticks})

    def rewind(self, value: Any) -> None:
        ticks = self._amount(value, "tw.time.rewind")
        if ticks is not None:
            self._record({"op": "advance", "ticks": -ticks})

    def set_minutes_per_tick(self, value: Any) -> None:
        ticks = self._amount(value, "tw.time.set_minutes_per_tick")
        if ticks is not None:
            self._record({"op": "tick_minutes", "ticks": max(0, ticks)})

    def reset_minutes_per_tick(self) -> None:
        self._record({"op": "tick_minutes", "ticks": None})

    def set_ticks_per_turn(self, value: Any) -> None:
        ticks = self._amount(value, "tw.time.set_ticks_per_turn")
        if ticks is not None:
            self._record({"op": "tick_minutes", "ticks": max(0, ticks)})

    def reset_ticks_per_turn(self) -> None:
        self._record({"op": "tick_minutes", "ticks": None})

    def pause(self) -> None:
        self._record({"op": "pause", "paused": True})

    def resume(self) -> None:
        self._record({"op": "pause", "paused": False})

    def allow_gm_time(self, allowed: bool = True) -> None:
        self._record({"op": "gm_control", "allowed": bool(allowed)})

    def reset_gm_time(self) -> None:
        self._record({"op": "gm_control", "allowed": None})

    # --- timers --------------------------------------------------------------------------

    @property
    def timers(self) -> list[dict[str, Any]]:
        return [dict(t) for t in self._clock["timers"]]

    def has_timer(self, timer_id: str) -> bool:
        return any(t.get("id") == str(timer_id) for t in self._clock["timers"])

    def at(self, when: Any, handler: Any, timer_id: Any = None, data: Any = None) -> Optional[str]:
        """Runs ``handler`` once the clock reaches ``when`` (elapsed ticks since the start)."""
        at = self._amount(when, "tw.time.at")
        return (
            None if at is None else self._add_timer("tw.time.at", at, handler, timer_id, data, None)
        )

    def after(
        self, delay: Any, handler: Any, timer_id: Any = None, data: Any = None
    ) -> Optional[str]:
        """Runs ``handler`` once ``delay`` ticks have passed from now."""
        ticks = self._amount(delay, "tw.time.after")
        if ticks is None:
            return None
        return self._add_timer("tw.time.after", self._ticks + ticks, handler, timer_id, data, None)

    def every(
        self,
        interval: Any,
        handler: Any,
        timer_id: Any = None,
        data: Any = None,
        start: Any = None,
    ) -> Optional[str]:
        """Runs ``handler`` each time ``interval`` ticks have passed (first at ``start``)."""
        step = self._amount(interval, "tw.time.every")
        if step is None or step <= 0:
            self._debug("tw.time.every ignored: the interval must be at least 1 tick.")
            return None
        first = self._ticks + step if start is None else self._amount(start, "tw.time.every")
        if first is None:
            return None
        return self._add_timer("tw.time.every", first, handler, timer_id, data, step)

    def cancel(self, timer_id: Any) -> bool:
        if not self.has_timer(timer_id):
            return False
        self._record({"op": "cancel_timer", "id": str(timer_id)})
        return True

    def _add_timer(
        self, api: str, at: int, handler: Any, timer_id: Any, data: Any, every: Optional[int]
    ) -> Optional[str]:
        name = handler_name(handler)
        if name is None:
            self._debug(f"{api} ignored: the handler must name a function of the init script.")
            return None
        if not is_json_safe(data):
            self._debug(f"{api} ignored: data must be plain values (text, numbers, lists, dicts).")
            return None
        new_id = str(timer_id).strip() if timer_id not in (None, "") else uuid4().hex[:8]
        if not self.has_timer(new_id) and len(self._clock["timers"]) >= MAX_TIMERS:
            self._debug(f"{api} ignored: at most {MAX_TIMERS} timers can be active.")
            return None
        timer = {"id": new_id, "at": max(0, at), "handler": name, "every": every, "data": data}
        self._record({"op": "add_timer", "timer": timer})
        return new_id
