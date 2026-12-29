"""In-game clock: narration ticks, pause state, GM time control and time events.

The elapsed in-game time (neutral atomic ``elapsed_ticks``, mirrored via ``SessionState.in_game_time``;
1 tick = 1 minute in ``calendar``/``relative`` modes) lives in ``SessionState.in_game_time``. Everything
else the clock needs at runtime is kept in ``entity_states["__game_clock__"]`` so it is part of every
checkpoint and save:

- ``paused``: no narration ticks and no GM time changes while true.
- ``minutes_per_tick``: script override of the adventure's ``ticks_per_turn`` / ``time_per_turn`` (None = default).
- ``gm_time_control``: script override of the adventure's ``gm_time_control`` (None = default).
- ``ticks``: number of narration ticks (turn count) that advanced the clock.
- ``timers``: runtime timers registered with ``tw.time.at/after/every``.
- ``fired_scripts``: keys of ``on_time_reached`` scripts that already fired.

Scripts never write this state directly: ``tw.time`` records ordered operations in
``ScriptChangeset.clock_ops`` and every changeset applier replays them with ``apply_clock_ops``.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Optional

from backend.engine.time.adapter import (
    initial_ticks_of,
    parse_to_ticks,
    ticks_per_unit_of,
    units_to_ticks,
)
from backend.engine.time.day_clock import DayMoment, day_moment

CLOCK_STATE_KEY = "__game_clock__"
# Same key as session_adventure.SESSION_MANIFEST_SNAPSHOT_KEY (API layer, not importable here).
_SNAPSHOT_KEY = "__manifest_snapshot__"
TIME_TRIGGER = "on_time_reached"
DEFAULT_TICKS_PER_TURN = 5
DEFAULT_MINUTES_PER_TICK = DEFAULT_TICKS_PER_TURN
MAX_TIMERS = 50
MAX_TIME = 10_000_000


def _empty_clock() -> dict[str, Any]:
    return {
        "paused": False,
        "minutes_per_tick": None,
        "gm_time_control": None,
        "ticks": 0,
        "timers": [],
        "fired_scripts": [],
    }


def _clamp_time(value: int) -> int:
    return max(0, min(MAX_TIME, int(value)))


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def to_minutes(
    value: Any,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> Optional[int]:
    """Parses a time amount: ``90``, ``'90'``, ``'1h 30m'``, ``'5t'``, ``'2u'``, ``'1:30'``."""
    return parse_to_ticks(value, time_system=time_system, time_config=time_config)


def get_elapsed_ticks(state: Any) -> int:
    """Reads neutral elapsed ticks from ``SessionState`` or a lightweight state fake."""
    raw = getattr(state, "elapsed_ticks", None)
    if raw is None:
        raw = getattr(state, "in_game_time", 0)
    return int(raw or 0)


def set_elapsed_ticks(state: Any, ticks: int) -> None:
    """Writes neutral elapsed ticks to ``state.in_game_time`` (and fake ``elapsed_ticks`` if present)."""
    clamped = _clamp_time(ticks)
    state.in_game_time = clamped
    if type(state).__name__ != "SessionState" and "elapsed_ticks" in getattr(state, "__dict__", {}):
        state.elapsed_ticks = clamped


def _adventure_value(adventure: Any, key: str) -> Any:
    if isinstance(adventure, dict):
        return adventure.get(key)
    return getattr(adventure, key, None)


def _snapshot_adventure(entity_states: Any) -> dict[str, Any]:
    snapshot = entity_states.get(_SNAPSHOT_KEY) if isinstance(entity_states, dict) else None
    adventure = snapshot.get("adventure") if isinstance(snapshot, dict) else None
    return adventure if isinstance(adventure, dict) else {}


def _time_config_of(state: Any, adventure: Any) -> dict[str, Any]:
    raw = getattr(state, "time_config", None) or _adventure_value(adventure, "time_config")
    return raw if isinstance(raw, dict) else {}


def _time_system_of(state: Any, adventure: Any) -> str:
    return str(
        getattr(state, "time_system", None)
        or _adventure_value(adventure, "time_system")
        or "calendar"
    )


def session_moment(state: Any, adventure: Any) -> Optional[DayMoment]:
    """The session's calendar moment; ``None`` when its time system has no days."""
    return day_moment(
        get_elapsed_ticks(state),
        _time_system_of(state, adventure),
        _time_config_of(state, adventure),
        getattr(state, "start_datetime", None),
    )


def session_time_system(state: Any, adventure: Any) -> str:
    """The time system the session plays with (its own copy, else the adventure's)."""
    return _time_system_of(state, adventure)


def session_time_config(state: Any, adventure: Any) -> dict[str, Any]:
    """The time settings the session plays with (its own copy, else the adventure's)."""
    return _time_config_of(state, adventure)


def default_ticks_per_turn(adventure: Any) -> int:
    """Ticks advanced per narration turn: ``ticks_per_turn`` -> ``time_per_turn`` -> default 5."""
    time_config = _adventure_value(adventure, "time_config")
    if isinstance(time_config, dict) and _is_number(time_config.get("ticks_per_turn")):
        return max(0, int(time_config["ticks_per_turn"]))
    explicit = _adventure_value(adventure, "ticks_per_turn")
    if _is_number(explicit):
        return max(0, int(explicit))
    legacy = _adventure_value(adventure, "time_per_turn")
    return DEFAULT_TICKS_PER_TURN if legacy is None else max(0, int(legacy))


default_minutes_per_tick = default_ticks_per_turn


def default_max_ticks_per_turn(adventure: Any) -> Optional[int]:
    """Max ticks per turn cap: ``max_ticks_per_turn`` -> ``max_time_per_turn`` -> None."""
    time_config = _adventure_value(adventure, "time_config")
    if isinstance(time_config, dict) and _is_number(time_config.get("max_ticks_per_turn")):
        return int(time_config["max_ticks_per_turn"])
    explicit = _adventure_value(adventure, "max_ticks_per_turn")
    if _is_number(explicit):
        return int(explicit)
    legacy = _adventure_value(adventure, "max_time_per_turn")
    if _is_number(legacy):
        return int(legacy)
    if isinstance(time_config, dict) and _is_number(time_config.get("max_time_per_turn")):
        return int(time_config["max_time_per_turn"])
    return None


def default_gm_time_control(adventure: Any) -> bool:
    value = _adventure_value(adventure, "gm_time_control")
    return True if value is None else bool(value)


def read_clock(entity_states: Any) -> dict[str, Any]:
    """A normalized, independent copy of the session's clock state."""
    clock = _empty_clock()
    raw = entity_states.get(CLOCK_STATE_KEY) if isinstance(entity_states, dict) else None
    if isinstance(raw, dict):
        clock.update({k: deepcopy(v) for k, v in raw.items() if k in clock})
    clock["timers"] = [t for t in clock["timers"] or [] if isinstance(t, dict)]
    clock["fired_scripts"] = [str(k) for k in clock["fired_scripts"] or []]
    return clock


def write_clock(entity_states: dict[str, Any], clock: dict[str, Any]) -> None:
    entity_states[CLOCK_STATE_KEY] = clock


def effective_ticks_per_turn(clock: dict[str, Any], adventure: Any) -> int:
    override = clock.get("minutes_per_tick")
    if override is None:
        override = clock.get("ticks_per_turn")
    return default_ticks_per_turn(adventure) if override is None else max(0, int(override))


effective_minutes_per_tick = effective_ticks_per_turn


def gm_time_allowed(clock: dict[str, Any], adventure: Any) -> bool:
    """Whether the GM (Pass 1) may change the time: not while paused, else override/default."""
    if clock.get("paused"):
        return False
    override = clock.get("gm_time_control")
    return default_gm_time_control(adventure) if override is None else bool(override)


def clock_view(state: Any, adventure: Any = None) -> dict[str, Any]:
    """Everything ``tw.time`` reads, resolved for one session."""
    entity_states = getattr(state, "entity_states", None) or {}
    source = adventure if adventure is not None else _snapshot_adventure(entity_states)
    elapsed = get_elapsed_ticks(state)
    default_step = default_ticks_per_turn(source)
    return {
        "elapsed_ticks": elapsed,
        "minutes": elapsed,
        "clock": read_clock(entity_states),
        "default_ticks_per_turn": default_step,
        "default_minutes_per_tick": default_step,
        "default_gm_time_control": default_gm_time_control(source),
        "time_system": _time_system_of(state, source),
        "time_config": _time_config_of(state, source),
        "start_datetime": getattr(state, "start_datetime", None),
    }


# --- Script operations -------------------------------------------------------------------


def _op_ticks(op: dict[str, Any], default: int = 0) -> int:
    raw = op.get("ticks") if op.get("ticks") is not None else op.get("minutes")
    return default if raw is None else int(raw)


def _op_set(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    return _clamp_time(_op_ticks(op, minutes))


def _op_advance(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    return _clamp_time(minutes + _op_ticks(op, 0))


def _op_pause(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    clock["paused"] = bool(op.get("paused", True))
    return minutes


def _op_tick_minutes(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    value = op.get("ticks") if "ticks" in op else op.get("minutes")
    clock["minutes_per_tick"] = None if value is None else max(0, int(value))
    return minutes


def _op_gm_control(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    value = op.get("allowed")
    clock["gm_time_control"] = None if value is None else bool(value)
    return minutes


def _op_add_timer(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    timer = op.get("timer")
    if not isinstance(timer, dict):
        return minutes
    timers = [t for t in clock["timers"] if t.get("id") != timer.get("id")]
    if len(timers) < MAX_TIMERS:
        timers.append(dict(timer))
    clock["timers"] = timers
    return minutes


def _op_cancel_timer(minutes: int, clock: dict[str, Any], op: dict[str, Any]) -> int:
    clock["timers"] = [t for t in clock["timers"] if t.get("id") != op.get("id")]
    return minutes


_OPS = {
    "set": _op_set,
    "advance": _op_advance,
    "pause": _op_pause,
    "tick_minutes": _op_tick_minutes,
    "tick_ticks": _op_tick_minutes,
    "gm_control": _op_gm_control,
    "add_timer": _op_add_timer,
    "cancel_timer": _op_cancel_timer,
}


def apply_clock_ops(
    minutes: int, clock: dict[str, Any], ops: list[dict[str, Any]]
) -> tuple[int, dict[str, Any]]:
    """Replays recorded ``tw.time`` operations in order; returns (elapsed_ticks, clock)."""
    result = deepcopy(clock)
    for op in ops or []:
        handler = _OPS.get(str(op.get("op") or ""))
        if handler is not None:
            minutes = handler(minutes, result, op)
    return _clamp_time(minutes), result


def apply_changeset_clock(state: Any, entity_states: dict[str, Any], ops: list[Any]) -> bool:
    """Applies a changeset's clock operations to a session; returns True when anything ran."""
    if not ops:
        return False
    elapsed, clock = apply_clock_ops(get_elapsed_ticks(state), read_clock(entity_states), ops)
    set_elapsed_ticks(state, elapsed)
    write_clock(entity_states, clock)
    return True


def is_json_safe(value: Any) -> bool:
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


# --- Narration ticks and GM requests -----------------------------------------------------


def narration_tick(minutes: int, clock: dict[str, Any], adventure: Any) -> tuple[int, int]:
    """One narration tick; returns (new ticks, elapsed). Mutates ``clock['ticks']``."""
    if clock.get("paused"):
        return minutes, 0
    step = effective_ticks_per_turn(clock, adventure)
    clock["ticks"] = int(clock.get("ticks") or 0) + 1
    new_ticks = _clamp_time(minutes + step)
    return new_ticks, new_ticks - minutes


def gm_extra_ticks(extra: int, adventure: Any) -> int:
    """GM-requested extra ticks, capped so a tick plus extra stays within ``max_ticks_per_turn``."""
    base = default_ticks_per_turn(adventure)
    max_turn = default_max_ticks_per_turn(adventure)
    total = base + int(extra)
    if max_turn is not None and int(max_turn) > 0:
        total = min(total, int(max_turn))
    return max(0, total) - base


gm_extra_minutes = gm_extra_ticks


def _uses_unit_scale(time_system: str, time_config: dict[str, Any]) -> bool:
    return time_system in ("custom_units", "units") or _is_number(time_config.get("ticks_per_unit"))


def _resolve_gm_override_ticks(
    event: Any, time_system: str, time_config: dict[str, Any]
) -> Optional[int]:
    override_units = getattr(event, "time_override_units", None)
    if override_units is not None:
        raw_ticks = units_to_ticks(float(override_units), time_system, time_config)
        return _clamp_time(raw_ticks - initial_ticks_of(time_system, time_config))
    override_minutes = getattr(event, "time_override_minutes", None)
    if override_minutes is not None:
        return _clamp_time(int(override_minutes))
    return None


def _resolve_gm_extra_ticks(event: Any, time_system: str, time_config: dict[str, Any]) -> int:
    extra_units = getattr(event, "extra_time_units", None)
    if extra_units is not None and float(extra_units) != 0:
        if _uses_unit_scale(time_system, time_config):
            return units_to_ticks(float(extra_units), time_system, time_config)
        return round(float(extra_units) * ticks_per_unit_of(time_system, time_config))
    return int(getattr(event, "extra_time_minutes", 0) or 0)


def apply_gm_time_request(state: Any, adventure: Any, event: Any) -> bool:
    """Applies Pass 1 time fields when GM time control is allowed; returns True on change."""
    if not gm_time_allowed(read_clock(state.entity_states), adventure):
        return False
    changed = False
    if getattr(event, "start_datetime_override", None):
        state.start_datetime = event.start_datetime_override
        changed = True
    time_system = _time_system_of(state, adventure)
    time_config = _time_config_of(state, adventure)
    override = _resolve_gm_override_ticks(event, time_system, time_config)
    if override is not None:
        set_elapsed_ticks(state, override)
        return True
    extra = _resolve_gm_extra_ticks(event, time_system, time_config)
    delta = gm_extra_ticks(extra, adventure) if extra else 0
    if delta:
        set_elapsed_ticks(state, get_elapsed_ticks(state) + delta)
        changed = True
    return changed


# --- Time events ---------------------------------------------------------------------------


def script_key(script: dict[str, Any]) -> str:
    sequence = script.get("sequence_id")
    base = str(script.get("id") or f"{TIME_TRIGGER}:{script.get('target_id') or ''}")
    return f"{sequence}:{base}" if sequence else base


def script_threshold(
    script: Any,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> Optional[int]:
    if not isinstance(script, dict) or script.get("trigger") != TIME_TRIGGER:
        return None
    if script.get("is_active") is False:
        return None
    return parse_to_ticks(
        script.get("target_id") or script.get("target"),
        time_system=time_system,
        time_config=time_config,
    )


def _due_scripts(
    elapsed_ticks: int,
    clock: dict[str, Any],
    scripts: list[Any],
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Due ``on_time_reached`` scripts; re-arms those whose threshold lies in the future again."""
    fired = set(clock["fired_scripts"])
    due: list[dict[str, Any]] = []
    for script in scripts or []:
        threshold = script_threshold(script, time_system=time_system, time_config=time_config)
        if threshold is None:
            continue
        key = script_key(script)
        if threshold > elapsed_ticks:
            fired.discard(key)
            continue
        if key in fired:
            continue
        fired.add(key)
        due.append({"kind": "script", "at": threshold, "id": key, "script": script})
    clock["fired_scripts"] = sorted(fired)
    return due


def _next_repeat(timer: dict[str, Any], elapsed_ticks: int) -> int:
    every = max(1, int(timer["every"]))
    at = int(timer["at"])
    missed = (elapsed_ticks - at) // every + 1
    return at + missed * every


def _due_timers(elapsed_ticks: int, clock: dict[str, Any]) -> list[dict[str, Any]]:
    due: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    for timer in clock["timers"]:
        if int(timer.get("at", 0)) > elapsed_ticks:
            remaining.append(timer)
            continue
        due.append({"kind": "timer", "at": int(timer["at"]), "id": timer.get("id"), "timer": timer})
        if timer.get("every"):
            remaining.append({**timer, "at": _next_repeat(timer, elapsed_ticks)})
    clock["timers"] = remaining
    return due


def collect_due_events(
    minutes: int,
    clock: dict[str, Any],
    scripts: list[Any],
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Time events that are due at ``minutes`` (elapsed ticks), oldest first. Marks them fired in ``clock``."""
    events = [
        *_due_scripts(minutes, clock, scripts, time_system=time_system, time_config=time_config),
        *_due_timers(minutes, clock),
    ]
    return sorted(events, key=lambda e: e["at"])


def time_event_payload(event: dict[str, Any], minutes: int) -> dict[str, Any]:
    """The ``time_event`` value a handler or ``on_time_reached`` script receives."""
    timer = event.get("timer") or {}
    return {
        "id": event.get("id"),
        "at": event.get("at"),
        "now": minutes,
        "elapsed_ticks": minutes,
        "data": deepcopy(timer.get("data")),
        "repeats": bool(timer.get("every")),
    }
