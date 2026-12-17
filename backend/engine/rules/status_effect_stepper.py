"""Chronological tick and turn-boundary execution for active status effects."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.status_effect_runtime import (
    _get_field,
    _set_field,
    apply_resource_deltas,
    effect_label_of,
    effective_status_interval,
    format_delta_summary,
    normalize_active_entry,
    status_effect_script_scope,
)

DEFAULT_MAX_CATCHUP_TICKS = 12

LEGACY_STATUS_TICKS: dict[str, dict[str, int]] = {
    "Poisoned": {"hp": -5},
    "Burning": {"hp": -10},
    "Bleeding": {"hp": -3, "stamina": -2},
    "Regenerating": {"hp": 5},
    "Resting": {"stamina": 3, "mana": 3},
}


def _is_expired_after_tick(entry: dict[str, Any], elapsed_ticks: int) -> bool:
    max_ticks = entry.get("max_ticks")
    if isinstance(max_ticks, int) and int(entry.get("ticks_fired", 0) or 0) >= max_ticks:
        return True
    next_tick = entry.get("next_tick_at")
    expires_at = entry.get("expires_at_tick")
    if isinstance(expires_at, int):
        if isinstance(next_tick, int) and next_tick > expires_at and elapsed_ticks >= expires_at:
            return True
        if next_tick is None and elapsed_ticks >= expires_at:
            return True
    return False


def _fast_forward_tick_cursor(next_tick: int, elapsed_ticks: int, interval: int) -> int:
    if next_tick > elapsed_ticks or interval <= 0:
        return next_tick
    behind = elapsed_ticks - next_tick
    steps = (behind // interval) + 1
    return next_tick + steps * interval


def _prepare_time_work(
    raw_list: list[Any],
    elapsed_ticks: int,
    catalog: dict[str, dict[str, Any]],
) -> tuple[list[Any], list[int]]:
    work: list[Any] = []
    time_indices: list[int] = []
    for row in raw_list:
        if isinstance(row, str):
            work.append(row)
            continue
        norm = normalize_active_entry(row, elapsed_ticks, catalog)
        if norm is None:
            continue
        defn = catalog.get(norm["effect_id"])
        work.append(norm)
        if not (defn and defn.get("tick_mode") == "turns"):
            time_indices.append(len(work) - 1)
    return work, time_indices


def _find_earliest_due_index(
    work: list[Any],
    time_indices: list[int],
    expired_indices: set[int],
    catchup_counts: dict[int, int],
    elapsed_ticks: int,
    max_catchup_ticks: int,
) -> tuple[Optional[int], int]:
    best_idx: Optional[int] = None
    best_at = elapsed_ticks + 1
    for idx in time_indices:
        if idx in expired_indices or catchup_counts.get(idx, 0) >= max_catchup_ticks:
            continue
        entry = work[idx]
        next_tick = entry.get("next_tick_at")
        expires_at = entry.get("expires_at_tick")
        if (
            isinstance(next_tick, int)
            and next_tick <= elapsed_ticks
            and (expires_at is None or next_tick <= expires_at)
            and next_tick < best_at
        ):
            best_idx, best_at = idx, next_tick
    return best_idx, best_at


def _build_tick_event(
    tick_at: int,
    entry: dict[str, Any],
    defn: Optional[dict[str, Any]],
    catalog: dict[str, dict[str, Any]],
    deltas: dict[str, int],
) -> dict[str, Any]:
    return {
        "tick_at": tick_at,
        "effect_id": entry["effect_id"],
        "effect": status_effect_script_scope(entry, catalog, tick_at),
        "definition": defn,
        "deltas": deltas,
        "script": str(defn.get("on_tick_script") or "") if defn else "",
    }


def _build_expire_event(
    tick_at: int,
    entry: dict[str, Any],
    defn: Optional[dict[str, Any]],
    catalog: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "tick_at": tick_at,
        "effect_id": entry["effect_id"],
        "effect": status_effect_script_scope(entry, catalog, tick_at),
        "definition": defn,
        "script": str(defn.get("on_expire_script") or "") if defn else "",
    }


def _finalize_remaining_time_entries(
    work: list[Any],
    time_indices: list[int],
    expired_indices: set[int],
    elapsed_ticks: int,
    catalog: dict[str, dict[str, Any]],
    expired_events: list[dict[str, Any]],
) -> bool:
    changed = False
    for idx in time_indices:
        if idx in expired_indices:
            continue
        entry = work[idx]
        defn = catalog.get(entry["effect_id"])
        interval = effective_status_interval(entry, defn)
        expires_at = entry.get("expires_at_tick")
        if isinstance(expires_at, int) and elapsed_ticks >= expires_at:
            expired_indices.add(idx)
            changed = True
            expired_events.append(_build_expire_event(expires_at, entry, defn, catalog))
            continue
        next_tick = entry.get("next_tick_at")
        if isinstance(next_tick, int) and next_tick <= elapsed_ticks and interval:
            entry["next_tick_at"] = _fast_forward_tick_cursor(next_tick, elapsed_ticks, interval)
            changed = True
    return changed


def step_due_time_status_effects(
    target: Any,
    elapsed_ticks: int,
    catalog: dict[str, dict[str, Any]],
    *,
    max_catchup_ticks: int = DEFAULT_MAX_CATCHUP_TICKS,
    clamp_hp_to_1: bool = False,
) -> dict[str, Any]:
    """Chronologically fires due ``time_ticks`` status ticks/expirations up to ``elapsed_ticks``."""
    raw_list = list(_get_field(target, "status_effects", None) or [])
    if not raw_list:
        return {"tick_events": [], "expired_events": [], "messages": [], "changed": False}

    work, time_indices = _prepare_time_work(raw_list, elapsed_ticks, catalog)
    tick_events: list[dict[str, Any]] = []
    expired_events: list[dict[str, Any]] = []
    messages: list[str] = []
    catchup_counts: dict[int, int] = {}
    expired_indices: set[int] = set()
    changed = False

    while True:
        best_idx, best_at = _find_earliest_due_index(
            work, time_indices, expired_indices, catchup_counts, elapsed_ticks, max_catchup_ticks
        )
        if best_idx is None:
            break
        entry = work[best_idx]
        defn = catalog.get(entry["effect_id"])
        interval = effective_status_interval(entry, defn)
        deltas, _ = apply_resource_deltas(
            target,
            defn.get("tick_effects") if defn else None,
            stacks=int(entry.get("stacks", 1) or 1),
            clamp_hp_to_1=clamp_hp_to_1,
        )
        entry["ticks_fired"] = int(entry.get("ticks_fired", 0) or 0) + 1
        catchup_counts[best_idx] = catchup_counts.get(best_idx, 0) + 1
        entry["next_tick_at"] = (best_at + interval) if interval else None
        changed = True
        msg = format_delta_summary(effect_label_of(entry, catalog), deltas)
        if msg:
            messages.append(msg)
        tick_events.append(_build_tick_event(best_at, entry, defn, catalog, deltas))
        if _is_expired_after_tick(entry, elapsed_ticks):
            expired_indices.add(best_idx)
            expired_events.append(_build_expire_event(best_at, entry, defn, catalog))

    if _finalize_remaining_time_entries(
        work, time_indices, expired_indices, elapsed_ticks, catalog, expired_events
    ):
        changed = True
    if expired_indices or changed:
        _set_field(
            target,
            "status_effects",
            [row for i, row in enumerate(work) if i not in expired_indices],
        )

    return {
        "tick_events": tick_events,
        "expired_events": expired_events,
        "messages": messages,
        "changed": changed,
    }


def _step_one_turn_entry(
    target: Any,
    entry: dict[str, Any],
    defn: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    elapsed_ticks: int,
    tick_events: list[dict[str, Any]],
    expired_events: list[dict[str, Any]],
    messages: list[str],
) -> bool:
    """Advances one ``tick_mode == 'turns'`` entry; returns True if it remains active."""
    turns = int(entry.get("turns_elapsed", 0) or 0) + 1
    entry["turns_elapsed"] = turns
    interval = effective_status_interval(entry, defn) or 1
    if turns % interval == 0:
        deltas, _ = apply_resource_deltas(
            target, defn.get("tick_effects"), stacks=int(entry.get("stacks", 1) or 1)
        )
        entry["ticks_fired"] = int(entry.get("ticks_fired", 0) or 0) + 1
        msg = format_delta_summary(effect_label_of(entry, catalog), deltas)
        if msg:
            messages.append(msg)
        tick_events.append(_build_tick_event(elapsed_ticks, entry, defn, catalog, deltas))
    dur = (
        entry.get("duration_override")
        if entry.get("duration_override") is not None
        else defn.get("duration_ticks")
    )
    max_ticks = entry.get("max_ticks")
    expired = (isinstance(max_ticks, int) and entry["ticks_fired"] >= max_ticks) or (
        isinstance(dur, int) and turns >= dur
    )
    if expired:
        expired_events.append(_build_expire_event(elapsed_ticks, entry, defn, catalog))
        return False
    return True


def _step_legacy_turn_string(target: Any, raw: str, messages: list[str]) -> None:
    legacy_deltas = LEGACY_STATUS_TICKS.get(raw)
    if not legacy_deltas:
        return
    applied, _ = apply_resource_deltas(target, legacy_deltas)
    msg = format_delta_summary(raw, applied)
    if msg:
        messages.append(msg)


def step_turn_status_effects(
    target: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    *,
    is_paused: bool = False,
    elapsed_ticks: int = 0,
) -> dict[str, Any]:
    """Advances ``tick_mode == 'turns'`` and legacy bare-string status effects on turn end."""
    raw_list = list(_get_field(target, "status_effects", None) or [])
    if is_paused or not raw_list:
        return {"tick_events": [], "expired_events": [], "messages": [], "changed": False}

    resolved_catalog = catalog or {}
    kept: list[Any] = []
    tick_events: list[dict[str, Any]] = []
    expired_events: list[dict[str, Any]] = []
    messages: list[str] = []
    changed = False

    for row in raw_list:
        if isinstance(row, str):
            kept.append(row)
            _step_legacy_turn_string(target, row, messages)
            continue
        entry = normalize_active_entry(row, elapsed_ticks, resolved_catalog)
        if entry is None:
            continue
        defn = resolved_catalog.get(entry["effect_id"])
        if not defn or defn.get("tick_mode") != "turns":
            kept.append(entry)
            continue
        changed = True
        if _step_one_turn_entry(
            target,
            entry,
            defn,
            resolved_catalog,
            elapsed_ticks,
            tick_events,
            expired_events,
            messages,
        ):
            kept.append(entry)

    if changed:
        _set_field(target, "status_effects", kept)

    return {
        "tick_events": tick_events,
        "expired_events": expired_events,
        "messages": messages,
        "changed": changed,
    }
