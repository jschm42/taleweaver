"""Opening hours and "NPC present" access of exits.

A closed shop is not a locked puzzle door: ``WorldExit.access`` says when the way *in* is open,
independent of ``is_locked``::

    {"open_hours": [["08:00", "12:00"], ["14:00", "18:00"]], "days": ["MON", ...],
     "requires_npc_present": "MARA", "closed_text": "The shutters are down."}

It applies from the exit's ``from_scene_id`` to its ``to_scene_id`` only. The way back is always
open, so nobody is trapped in a shop after closing time. A closed exit lets the player pass with
the exit's key item, or while a script holds it open (``tw.exits.set_access``, stored in
``entity_states["__exit_access__"]``).

This module is pure; ``engine/interaction/exit_access_flow.py`` loads the gate for a session.
Spec: docs/specs/exit_access.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.engine.time.day_clock import DayMoment
from backend.engine.time.day_windows import (
    MINUTES_PER_DAY,
    WEEKDAYS,
    format_clock,
    is_window_open,
    parse_clock,
    parse_days,
    runs_on_day,
    window_bounds,
)

ACCESS_FIELD = "access"
ACCESS_STATE_KEY = "__exit_access__"
MAX_OPEN_WINDOWS = 4
MAX_CLOSED_TEXT = 200
MAX_NPC_ID = 50
OPEN, CLOSED, AUTO = "open", "closed", "auto"
DEFAULT_CLOSED_TEXT = "It is closed."
_SEARCH_DAYS = 8


# --- Stored form ---------------------------------------------------------------------------


def _clean_text(raw: Any) -> str:
    return " ".join(str(raw or "").split())[:MAX_CLOSED_TEXT]


def _hours_pair(raw: Any) -> Optional[list[str]]:
    """``["08:00", "18:00"]``, ``"08:00-18:00"`` or ``{from(_time), to(_time)}`` -> stored pair."""
    if isinstance(raw, str):
        raw = raw.split("-")
    elif isinstance(raw, dict):
        raw = [raw.get("from") or raw.get("from_time"), raw.get("to") or raw.get("to_time")]
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    start, end = parse_clock(raw[0]), parse_clock(raw[1])
    return None if start is None or end is None else [format_clock(start), format_clock(end)]


def normalize_access(raw: Any) -> Optional[dict[str, Any]]:
    """The stored form, or ``None`` when nothing restricts the exit."""
    if not isinstance(raw, dict):
        return None
    hours = raw.get("open_hours")
    pairs = [_hours_pair(entry) for entry in (hours if isinstance(hours, list) else [])]
    windows = [pair for pair in pairs if pair][:MAX_OPEN_WINDOWS]
    days = parse_days(raw.get("days"))
    npc_id = str(raw.get("requires_npc_present") or "").replace("##", "").strip()[:MAX_NPC_ID]
    if days and not windows:
        # "Only on Sundays" without hours means the whole day.
        windows = [["00:00", "00:00"]]
    access: dict[str, Any] = {}
    if windows:
        access["open_hours"] = windows
    if days:
        access["days"] = days
    if npc_id:
        access["requires_npc_present"] = npc_id
    if not access:
        return None
    text = _clean_text(raw.get("closed_text"))
    if text:
        access["closed_text"] = text
    return access


def access_of(world_exit: Any) -> dict[str, Any]:
    """The access rules of an exit row or dict; empty without any."""
    raw = (
        world_exit.get(ACCESS_FIELD)
        if isinstance(world_exit, Mapping)
        else getattr(world_exit, ACCESS_FIELD, None)
    )
    return normalize_access(raw) or {}


def uses_hours(world_exit: Any) -> bool:
    return bool(access_of(world_exit).get("open_hours"))


# --- Opening hours --------------------------------------------------------------------------


def _windows(access: Mapping[str, Any]) -> list[dict[str, Any]]:
    days = access.get("days")
    return [
        {"from": start, "to": end, **({"days": days} if days else {})}
        for start, end in access.get("open_hours") or []
    ]


def next_opening(windows: list[dict[str, Any]], moment: DayMoment) -> Optional[int]:
    """Absolute minute of the next window start after ``moment``; ``None`` when never."""
    starts = [
        day * MINUTES_PER_DAY + window_bounds(window)[0]
        for window in windows
        for day in range(moment.day, moment.day + _SEARCH_DAYS)
        if runs_on_day(window, moment, day)
    ]
    return min((start for start in starts if start > moment.absolute), default=None)


# --- The gate -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Closure:
    """Why an exit is closed right now."""

    text: str
    opens_at: str = ""
    # Weekday of the opening, only when it is neither today nor tomorrow.
    opens_day: str = ""

    @property
    def note(self) -> str:
        """``closed, opens 08:00`` / ``closed, opens MON 08:00`` / ``closed``."""
        when = " ".join(part for part in (self.opens_day, self.opens_at) if part)
        return f"closed, opens {when}" if when else "closed"

    def as_dict(self) -> dict[str, str]:
        return {"text": self.text, "opens_at": self.opens_at, "opens_day": self.opens_day}


def _closure_by_hours(
    windows: list[dict[str, Any]], moment: DayMoment, text: str
) -> Optional[Closure]:
    if any(is_window_open(window, moment) for window in windows):
        return None
    opening = next_opening(windows, moment)
    if opening is None:
        return Closure(text)
    day, minute = divmod(opening, MINUTES_PER_DAY)
    weekday = moment.weekday_of(day) if day - moment.day > 1 else None
    return Closure(text, format_clock(minute), "" if weekday is None else WEEKDAYS[weekday])


def _norm(raw: Any) -> str:
    return str(raw or "").strip().upper()


def route_key(from_scene_id: Any, to_scene_id: Any) -> str:
    return f"{_norm(from_scene_id)}:{_norm(to_scene_id)}"


@dataclass
class ExitGate:
    """What decides whether exits are open now; the default lets everybody pass.

    ``npc_scenes`` holds the scene of every present NPC and "" for one that is hidden or
    defeated. An NPC missing from it does not exist in the session and closes nothing.
    ``moment`` is ``None`` without a running calendar clock: opening hours then do nothing.
    """

    enabled: bool = False
    moment: Optional[DayMoment] = None
    npc_scenes: Mapping[str, str] = field(default_factory=dict)
    item_ids: frozenset[str] = frozenset()
    overrides: Mapping[str, Any] = field(default_factory=dict)

    def closure(self, world_exit: Any, from_scene_id: Any = None) -> Optional[Closure]:
        """Why the player cannot use the exit from ``from_scene_id`` (default: its own start)."""
        start, end = _norm(world_exit.from_scene_id), _norm(world_exit.to_scene_id)
        here = _norm(from_scene_id) or start
        if not self.enabled or here not in (start, end):
            return None
        override = self._override(start, end) if here == start else self._override(end, start)
        if override is not None:
            mode, text = override
            return Closure(text) if mode == CLOSED else None
        if here != start or _norm(getattr(world_exit, "item_to_unlock", "")) in self.item_ids:
            return None
        return self._rule_closure(access_of(world_exit), {start, end})

    def _override(self, start: str, end: str) -> Optional[tuple[str, str]]:
        entry = self.overrides.get(route_key(start, end))
        if not isinstance(entry, Mapping) or entry.get("mode") not in (OPEN, CLOSED):
            return None
        return str(entry["mode"]), str(entry.get("text") or "") or DEFAULT_CLOSED_TEXT

    def _rule_closure(self, access: dict[str, Any], scenes: set[str]) -> Optional[Closure]:
        text = access.get("closed_text") or DEFAULT_CLOSED_TEXT
        windows = _windows(access)
        if windows and self.moment is not None:
            closure = _closure_by_hours(windows, self.moment, text)
            if closure is not None:
                return closure
        npc_scene = self.npc_scenes.get(_norm(access.get("requires_npc_present")))
        return Closure(text) if npc_scene is not None and _norm(npc_scene) not in scenes else None


def closure_of(world_exit: Any) -> Optional[Closure]:
    """What ``mark_closed_exits`` found; ``None`` for an open or unmarked exit."""
    closure = getattr(world_exit, "closure", None)
    return closure if isinstance(closure, Closure) else None


# --- Script override -------------------------------------------------------------------------


def read_overrides(entity_states: Any) -> dict[str, Any]:
    raw = entity_states.get(ACCESS_STATE_KEY) if isinstance(entity_states, dict) else None
    return dict(raw) if isinstance(raw, dict) else {}


def apply_access_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays the ordered ``ScriptChangeset.exit_access_ops`` (every changeset applier)."""
    valid = [op for op in ops or [] if isinstance(op, dict) and op.get("mode")]
    if not valid:
        return
    overrides = read_overrides(entity_states)
    for op in valid:
        key = route_key(op.get("from_scene_id"), op.get("to_scene_id"))
        if op["mode"] in (OPEN, CLOSED):
            overrides[key] = {"mode": op["mode"], "text": _clean_text(op.get("reason"))}
        else:
            overrides.pop(key, None)
    entity_states[ACCESS_STATE_KEY] = overrides


# --- Generation ------------------------------------------------------------------------------


def switch_clock_on_for_hours(manifest: dict[str, Any]) -> None:
    """A generated world with opening hours gets the clock, without which they do nothing."""
    exits = [entry for entry in manifest.get("exits") or [] if isinstance(entry, dict)]
    if any(uses_hours(entry) for entry in exits):
        manifest["clock_enabled"] = True
