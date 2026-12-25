"""Opening hours of exits: a closed shop is not a locked puzzle door.

``WorldExit.access`` (JSON, separate from ``is_locked``)::

    {"open_hours": [["08:00", "12:00"], ["14:00", "18:00"]], "days": ["MON", ...],
     "requires_npc_present": "BAKER", "closed_text": "The shutters are down."}

The rule applies from ``from_scene_id`` to ``to_scene_id`` only: whoever is inside may always
leave. Hours need the clock with a time of day and weekdays a calendar date; what cannot be
judged never closes an exit. A carried key (``item_to_unlock``) and a script
(``tw.exits.set_access``) overrule the rule. Everything here is pure; the session side is
``engine/interaction/exit_access_flow.py``. Spec: docs/specs/exit_opening_hours.md.
"""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Optional

from backend.engine.rules.npc_routines import WEEKDAYS, format_clock, parse_clock, parse_days
from backend.engine.time.day_clock import DayMoment

ACCESS_STATE_KEY = "__exit_access__"
MAX_HOURS = 4
MAX_CLOSED_TEXT = 255
MINUTES_PER_DAY = 1440
OPEN, CLOSED, AUTO = "open", "closed", "auto"
ACCESS_MODES = (OPEN, CLOSED, AUTO)


# --- Stored form ---------------------------------------------------------------------------


def _hours_pair(raw: Any) -> Optional[list[str]]:
    """``["08:00", "18:00"]``, ``"08:00-18:00"`` or ``{from, to}`` -> the stored pair."""
    if isinstance(raw, dict):
        parts: list[Any] = [
            raw.get("from") or raw.get("from_time"),
            raw.get("to") or raw.get("to_time"),
        ]
    elif isinstance(raw, str):
        parts = raw.split("-")
    else:
        parts = list(raw) if isinstance(raw, (list, tuple)) else []
    times = [parse_clock(part) for part in parts]
    if len(times) != 2 or times[0] is None or times[1] is None:
        return None
    return [format_clock(times[0]), format_clock(times[1])]


def normalize_hours(raw: Any) -> list[list[str]]:
    pairs = [_hours_pair(entry) for entry in (raw if isinstance(raw, list) else [])]
    return [pair for pair in pairs if pair][:MAX_HOURS]


def normalize_access(raw: Any) -> Optional[dict[str, Any]]:
    """The stored access rule, or ``None`` when nothing in it could ever close the exit."""
    if not isinstance(raw, dict):
        return None
    access: dict[str, Any] = {}
    hours = normalize_hours(raw.get("open_hours"))
    days = parse_days(raw.get("days"))
    npc_id = str(raw.get("requires_npc_present") or "").replace("##", "").strip().upper()
    if days and not hours:
        hours = [["00:00", "00:00"]]
    if hours:
        access["open_hours"] = hours
    if days:
        access["days"] = days
    if npc_id:
        access["requires_npc_present"] = npc_id
    if not access:
        return None
    text = " ".join(str(raw.get("closed_text") or "").split())[:MAX_CLOSED_TEXT]
    if text:
        access["closed_text"] = text
    return access


def rename_access_npc(raw: Any, old_id: str, new_id: str) -> Optional[dict[str, Any]]:
    """The rule with the renamed NPC, or ``None`` when it does not name ``old_id``."""
    access = normalize_access(raw)
    if access is None or access.get("requires_npc_present") != old_id.upper():
        return None
    return {**access, "requires_npc_present": new_id.upper()}


def switch_clock_on_for_hours(manifest: dict[str, Any]) -> None:
    """A generated world with opening hours gets the clock, without which they do nothing."""
    exits = [entry for entry in manifest.get("exits") or [] if isinstance(entry, dict)]
    if any((normalize_access(entry.get("access")) or {}).get("open_hours") for entry in exits):
        manifest["clock_enabled"] = True


# --- Open or closed ------------------------------------------------------------------------


@dataclass(frozen=True)
class ClosedExit:
    """Why an exit is closed: ``text`` for the player, ``note`` for lists and the map."""

    text: str
    note: str = CLOSED


def _openings(access: dict[str, Any], moment: DayMoment) -> Iterator[tuple[int, int]]:
    """(start, end) in absolute minutes from yesterday to a week ahead, earliest first."""
    days = access.get("days")
    for day in range(moment.day - 1, moment.day + 8):
        weekday = moment.weekday_of(day)
        # Without a calendar date the weekday is unknown: the hours apply every day.
        if days and weekday is not None and WEEKDAYS[weekday] not in days:
            continue
        spans = []
        for first, last in access["open_hours"]:
            start, end = parse_clock(first) or 0, parse_clock(last) or 0
            begin = day * MINUTES_PER_DAY + start
            spans.append((begin, begin + ((end - start) % MINUTES_PER_DAY or MINUTES_PER_DAY)))
        yield from sorted(spans)


def _opens_label(start: int, moment: DayMoment) -> str:
    day, minute = divmod(start, MINUTES_PER_DAY)
    weekday = moment.weekday_of(day)
    if day - moment.day > 1 and weekday is not None:
        return f"{WEEKDAYS[weekday].capitalize()} {format_clock(minute)}"
    return format_clock(minute)


def closed_by_hours(access: dict[str, Any], moment: Optional[DayMoment]) -> Optional[ClosedExit]:
    if moment is None or not access.get("open_hours"):
        return None
    openings = list(_openings(access, moment))
    if any(start <= moment.absolute < end for start, end in openings):
        return None
    upcoming = next((start for start, _ in openings if start > moment.absolute), None)
    opens = _opens_label(upcoming, moment) if upcoming is not None else ""
    text = access.get("closed_text") or "It is closed."
    if not opens:
        return ClosedExit(text)
    return ClosedExit(f"{text} It opens at {opens}.", f"{CLOSED}, opens {opens}")


def closed_by_absence(access: dict[str, Any], npc_present: bool) -> Optional[ClosedExit]:
    if npc_present or not access.get("requires_npc_present"):
        return None
    return ClosedExit(access.get("closed_text") or "It is closed. Nobody is there right now.")


def closed_note(world_exit: Any) -> str:
    """The note ``exit_access_flow.mark_closed_exits`` left on a loaded exit; "" = open."""
    return str(getattr(world_exit, "closed_note", None) or "")


# --- Script override -----------------------------------------------------------------------


def exit_key(from_scene_id: Any, to_scene_id: Any) -> str:
    return f"{from_scene_id}:{to_scene_id}".upper()


def access_override(entity_states: Any, key: str) -> Optional[dict[str, Any]]:
    """The script's ``{"mode": "open" | "closed", "text"}`` for an exit, if any."""
    store = entity_states.get(ACCESS_STATE_KEY) if isinstance(entity_states, dict) else None
    entry = store.get(key) if isinstance(store, dict) else None
    return entry if isinstance(entry, dict) and entry.get("mode") in (OPEN, CLOSED) else None


def apply_exit_access_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays ``ScriptChangeset.exit_access_ops`` in place (every changeset applier)."""
    valid = [op for op in ops or [] if isinstance(op, dict) and op.get("mode") in ACCESS_MODES]
    if not valid:
        return
    raw = entity_states.get(ACCESS_STATE_KEY)
    store = deepcopy(raw) if isinstance(raw, dict) else {}
    for op in valid:
        key = exit_key(op.get("from_scene_id"), op.get("to_scene_id"))
        if op["mode"] == AUTO:
            store.pop(key, None)
            continue
        store[key] = {"mode": op["mode"], "text": str(op.get("text") or "")[:MAX_CLOSED_TEXT]}
    entity_states[ACCESS_STATE_KEY] = store
