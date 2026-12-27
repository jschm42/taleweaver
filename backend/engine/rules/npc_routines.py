"""NPC daily routines: where a character is at which time of day.

Authors list time windows per NPC in ``metadata_json["routine"]``::

    [{"from": "08:00", "to": "18:00", "days": ["MON", ...], "scene_id": "BAKERY",
      "position": "behind the counter", "activity": "selling bread", "outfit": "a white apron"}]

The first window that contains the current time wins; a window may cross midnight and then
belongs to the day it starts on. Outside every window the character is at its own start scene.

``due_location`` is a pure function. The session keeps, in ``entity_states["__routines__"]``,
per NPC which window it was last placed for (``key``). An NPC only moves when that key
changes, so a Game Master or script move holds until the next window begins or ends.
The turn side lives in ``engine/turn/npc_routine_flow.py``. Spec: docs/specs/npc_routines.md.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Optional

from backend.engine.time.day_clock import DayMoment

ROUTINE_KEY = "routine"
STAY_KEY = "stay_while_engaged"
ROUTINES_STATE_KEY = "__routines__"
ROUTINES_PAUSED_KEY = "routines_paused"
WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
MAX_WINDOWS = 12
MINUTES_PER_DAY = 1440
_TEXT_LIMITS = {"position": 80, "activity": 120, "outfit": 80}
_DAY_GROUPS = {
    "WEEKDAYS": WEEKDAYS[:5],
    "WEEKEND": WEEKDAYS[5:],
    "DAILY": WEEKDAYS,
    "ALL": WEEKDAYS,
}
_CLOCK = re.compile(r"^([01]?\d|2[0-4]):([0-5]\d)$")


# --- Stored form ---------------------------------------------------------------------------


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


def _first(raw: dict[str, Any], *keys: str) -> Any:
    return next((raw[key] for key in keys if raw.get(key) not in (None, "")), None)


def normalize_window(raw: Any) -> Optional[dict[str, Any]]:
    """One stored window, or ``None`` without a scene or with an unreadable time."""
    if not isinstance(raw, dict):
        return None
    scene_id = str(_first(raw, "scene_id", "scene") or "").replace("##", "").strip()
    start = parse_clock(_first(raw, "from", "from_time") or "00:00")
    end = parse_clock(_first(raw, "to", "to_time") or "00:00")
    if not scene_id or start is None or end is None:
        return None
    window: dict[str, Any] = {
        "from": format_clock(start),
        "to": format_clock(end),
        "scene_id": scene_id,
    }
    days = parse_days(raw.get("days"))
    if days:
        window["days"] = days
    for key, limit in _TEXT_LIMITS.items():
        text = " ".join(str(raw.get(key) or "").split())[:limit]
        if text:
            window[key] = text
    return window


def normalize_routine(raw: Any) -> list[dict[str, Any]]:
    windows = [normalize_window(entry) for entry in (raw if isinstance(raw, list) else [])]
    return [window for window in windows if window][:MAX_WINDOWS]


def routine_of(metadata: Any) -> list[dict[str, Any]]:
    """The routine of an NPC's ``metadata_json``; empty when it has none."""
    return normalize_routine(metadata.get(ROUTINE_KEY) if isinstance(metadata, dict) else None)


def stays_while_engaged(metadata: Any) -> bool:
    return isinstance(metadata, dict) and metadata.get(STAY_KEY) is True


def _is_true(raw: Any) -> bool:
    return raw is True or str(raw).strip().lower() in ("true", "yes", "on")


def store_routine_fields(metadata: dict[str, Any], values: dict[str, Any]) -> None:
    """Writes the routine fields present in ``values`` in stored form (``None`` = untouched)."""
    if values.get(ROUTINE_KEY) is not None:
        metadata[ROUTINE_KEY] = normalize_routine(values[ROUTINE_KEY])
    if values.get(STAY_KEY) is not None:
        metadata[STAY_KEY] = _is_true(values[STAY_KEY])
    normalize_routine_metadata(metadata)


def normalize_routine_metadata(metadata: dict[str, Any]) -> None:
    """Normalizes the routine fields of ``metadata_json`` in place; empty values are dropped."""
    routine = routine_of(metadata)
    stay = _is_true(metadata.get(STAY_KEY))
    metadata.pop(ROUTINE_KEY, None)
    metadata.pop(STAY_KEY, None)
    if routine:
        metadata[ROUTINE_KEY] = routine
    if stay:
        metadata[STAY_KEY] = True


def routine_fields(metadata: Any) -> dict[str, Any]:
    """The editor view of both fields."""
    return {ROUTINE_KEY: routine_of(metadata), STAY_KEY: stays_while_engaged(metadata)}


# --- Where an NPC is due --------------------------------------------------------------------


@dataclass(frozen=True)
class DuePlace:
    """Where an NPC should be now. ``key`` names the window occurrence."""

    scene_id: str
    key: str
    position: str = ""
    activity: str = ""
    outfit: str = ""
    until: str = ""


def _bounds(window: dict[str, Any]) -> tuple[int, int]:
    """(start minute, length); equal times mean a full day."""
    start, end = parse_clock(window["from"]) or 0, parse_clock(window["to"]) or 0
    return start, (end - start) % MINUTES_PER_DAY or MINUTES_PER_DAY


def _runs_on(window: dict[str, Any], moment: DayMoment, day: int) -> bool:
    days = window.get("days")
    if not days:
        return True
    weekday = moment.weekday_of(day)
    return weekday is not None and WEEKDAYS[weekday] in days


def _is_open(window: dict[str, Any], moment: DayMoment) -> bool:
    start, length = _bounds(window)
    return any(
        _runs_on(window, moment, day)
        and 0 <= moment.absolute - (day * MINUTES_PER_DAY + start) < length
        for day in (moment.day, moment.day - 1)
    )


def _last_change(routine: list[dict[str, Any]], moment: DayMoment) -> int:
    """The latest start or end of any window up to now (absolute minutes)."""
    latest = 0
    for window in routine:
        start, length = _bounds(window)
        for day in range(moment.day - 8, moment.day + 1):
            if not _runs_on(window, moment, day):
                continue
            begin = day * MINUTES_PER_DAY + start
            latest = max(latest, *(t for t in (begin, begin + length, 0) if t <= moment.absolute))
    return latest


def due_location(routine: list[dict[str, Any]], home: str, moment: DayMoment) -> DuePlace:
    """Where the routine puts the NPC at ``moment``: the first open window, else ``home``."""
    key = str(_last_change(routine, moment))
    window = next((w for w in routine if _is_open(w, moment)), None)
    if window is None:
        return DuePlace(scene_id=home, key=key)
    return DuePlace(
        scene_id=window["scene_id"],
        key=key,
        position=window.get("position", ""),
        activity=window.get("activity", ""),
        outfit=window.get("outfit", ""),
        until=window["to"],
    )


# --- Session state -------------------------------------------------------------------------


def read_routines(entity_states: Any) -> dict[str, Any]:
    """An independent copy: ``{"scene": <last narrated scene>, "npcs": {ID: record}}``."""
    raw = entity_states.get(ROUTINES_STATE_KEY) if isinstance(entity_states, dict) else None
    data = deepcopy(raw) if isinstance(raw, dict) else {}
    npcs = data.get("npcs")
    data["npcs"] = npcs if isinstance(npcs, dict) else {}
    return data


def routine_record(data: dict[str, Any], npc_id: Any) -> dict[str, Any]:
    """The mutable record of one NPC inside ``data``."""
    record: dict[str, Any] = data["npcs"].setdefault(str(npc_id).upper(), {})
    return record


def _override_place(
    record: dict[str, Any], routine_place: DuePlace, elapsed: int
) -> Optional[DuePlace]:
    """The script override while it lasts; an ended one is removed from ``record``."""
    override = record.get("override")
    if not isinstance(override, dict):
        return None
    until = override.get("until")
    # Without an end it lasts until the routine's next window change.
    window = override.setdefault("window", routine_place.key)
    if (window != routine_place.key) if until is None else (elapsed >= int(until)):
        record.pop("override", None)
        return None
    return DuePlace(
        scene_id=str(override.get("scene_id") or ""),
        key=f"override:{override.get('scene_id')}",
        activity=str(override.get("activity") or ""),
    )


def current_place(
    metadata: Any, record: dict[str, Any], moment: DayMoment, elapsed: int
) -> Optional[DuePlace]:
    """Where the NPC is due now, script override first; ``None`` without a routine."""
    routine = routine_of(metadata)
    if not routine:
        return None
    place = due_location(routine, str(record.get("home") or ""), moment)
    return _override_place(record, place, elapsed) or place


# --- Script operations ---------------------------------------------------------------------


def _op_pause(record: dict[str, Any], op: dict[str, Any]) -> None:
    record["paused"] = True


def _op_resume(record: dict[str, Any], op: dict[str, Any]) -> None:
    record.pop("paused", None)
    record.pop("override", None)
    # Forget the last placement, so the NPC returns to its routine right away.
    record.pop("key", None)


def _op_override(record: dict[str, Any], op: dict[str, Any]) -> None:
    record.pop("paused", None)
    record.pop("key", None)
    record["override"] = {
        "scene_id": str(op.get("scene_id") or ""),
        "until": op.get("until"),
        "activity": str(op.get("activity") or "")[: _TEXT_LIMITS["activity"]],
    }


_OPS = {"pause": _op_pause, "resume": _op_resume, "override": _op_override}


def apply_routine_op(data: dict[str, Any], op: dict[str, Any]) -> None:
    """Applies one ``tw.npcs`` routine operation to ``read_routines`` data in place."""
    handler = _OPS.get(str(op.get("op") or ""))
    if handler is not None and op.get("npc_id"):
        handler(routine_record(data, op["npc_id"]), op)


def apply_routine_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays the ordered ``ScriptChangeset.routine_ops`` in place (every changeset applier)."""
    valid = [op for op in ops or [] if isinstance(op, dict)]
    if not valid:
        return
    data = read_routines(entity_states)
    for op in valid:
        apply_routine_op(data, op)
    entity_states[ROUTINES_STATE_KEY] = data


# --- Generation ----------------------------------------------------------------------------


def switch_clock_on_for_routines(manifest: dict[str, Any]) -> None:
    """A generated world with daily routines gets the clock, without which they do nothing."""
    npcs = [npc for npc in manifest.get("npcs") or [] if isinstance(npc, dict)]
    if any(normalize_routine(npc.get(ROUTINE_KEY)) for npc in npcs):
        manifest["clock_enabled"] = True
