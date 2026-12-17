"""Runtime status-effect state normalization, catalog lookup, stacking, and mutations."""

from __future__ import annotations

import re
from collections.abc import Mapping
from copy import deepcopy
from typing import Any, Optional

from backend.engine.rules.status_effects import (
    RESOURCE_EFFECT_KEYS,
    STAT_MODIFIER_KEYS,
    normalize_effect_id,
    normalize_status_effect_def,
)

RESOURCE_CAP = 200
_SIGNED_EXPR_RE = re.compile(r"^([+-]?)\s*(.+)$")

LEGACY_STATUS_MODIFIERS: dict[str, dict[str, int]] = {
    "Weakened": {"strength": -2, "dexterity": -2},
    "Poisoned": {"strength": -1},
    "Enraged": {"strength": 3, "armor_class": -2},
    "Blessed": {"armor_class": 2, "wisdom": 2},
}

CATEGORY_BADGE_COLORS: dict[str, str] = {
    "poison": "#22c55e",
    "disease": "#84cc16",
    "ailment": "#f59e0b",
    "need": "#eab308",
    "buff": "#38bdf8",
    "debuff": "#f97316",
    "curse": "#a855f7",
}

_DELTA_LABELS: dict[str, str] = {"hp": "HP", "stamina": "Stamina", "mana": "Mana"}


def _get_field(target: Any, key: str, default: Any = None) -> Any:
    if isinstance(target, dict):
        return target.get(key, default)
    return getattr(target, key, default)


def _set_field(target: Any, key: str, value: Any) -> None:
    if isinstance(target, dict):
        target[key] = value
        return
    setattr(target, key, value)


def _max_resource(target: Any, key: str) -> int:
    if isinstance(target, dict):
        raw = target.get(f"max_{key}")
        return (
            int(raw)
            if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0
            else RESOURCE_CAP
        )
    stats = getattr(target, "stats", None)
    if isinstance(stats, dict):
        stat_max = stats.get(f"max_{key}")
        if isinstance(stat_max, int) and not isinstance(stat_max, bool) and stat_max > 0:
            return int(stat_max)
    attr_max = getattr(target, f"max_{key}", None)
    return (
        int(attr_max)
        if isinstance(attr_max, int) and not isinstance(attr_max, bool) and attr_max > 0
        else RESOURCE_CAP
    )


def evaluate_effect_delta(raw: Any, stacks: int = 1) -> int:
    """Evaluates an integer or dice-string delta (supports leading ``-``), scaled by stacks."""
    count = max(1, int(stacks or 1))
    if isinstance(raw, int) and not isinstance(raw, bool):
        return int(raw) * count
    if not isinstance(raw, str):
        return 0
    text = raw.strip()
    if not text:
        return 0
    match = _SIGNED_EXPR_RE.match(text)
    if not match:
        return 0
    sign = -1 if match.group(1) == "-" else 1
    body = match.group(2).strip()
    if body.isdigit():
        return sign * int(body) * count
    from backend.engine.rules.skill_check import parse_dice

    return sign * sum(parse_dice(body) for _ in range(count))


def apply_resource_deltas(
    target: Any,
    effects: Optional[Mapping[str, int | str]],
    *,
    stacks: int = 1,
    clamp_hp_to_1: bool = False,
) -> tuple[dict[str, int], int]:
    """Applies ``{hp, stamina, mana}`` deltas to an Avatar/NPC and returns ``(deltas, new_hp)``."""
    cur_hp = int(_get_field(target, "hp", 0) or 0)
    if not effects:
        return {}, cur_hp
    deltas: dict[str, int] = {}
    for key in RESOURCE_EFFECT_KEYS:
        if key not in effects:
            continue
        delta = evaluate_effect_delta(effects[key], stacks=stacks)
        if delta == 0:
            continue
        cur = int(_get_field(target, key, 0) or 0)
        new_val = max(0, min(_max_resource(target, key), cur + delta))
        if key == "hp" and clamp_hp_to_1 and cur > 0 and new_val < 1:
            new_val = 1
        actual = new_val - cur
        _set_field(target, key, new_val)
        if actual != 0:
            deltas[key] = actual
    return deltas, int(_get_field(target, "hp", 0) or 0)


def format_delta_summary(label: str, deltas: dict[str, int]) -> str:
    """Formats applied resource deltas for a system log message."""
    parts = [
        f"{_DELTA_LABELS[k]} {v:+d}" for k in RESOURCE_EFFECT_KEYS if (v := deltas.get(k, 0)) != 0
    ]
    return f"[{label}] {', '.join(parts)}" if parts else ""


def build_status_catalog(status_defs: Any) -> dict[str, dict[str, Any]]:
    """Builds ``{EFFECT_ID: normalized_def}`` from a manifest ``status_effects`` list."""
    if not isinstance(status_defs, list):
        return {}
    catalog: dict[str, dict[str, Any]] = {}
    for item in status_defs:
        if isinstance(item, dict):
            norm = normalize_status_effect_def(item)
        elif hasattr(item, "model_dump"):
            norm = normalize_status_effect_def(item.model_dump())
        else:
            continue
        if norm and norm.get("id"):
            catalog[norm["id"]] = norm
    return catalog


def get_status_catalog(adventure: Any, entity_states: Any = None) -> dict[str, dict[str, Any]]:
    """Reads the status-effect catalog from an adventure or the session's manifest snapshot."""
    raw = (
        adventure.get("status_effects")
        if isinstance(adventure, dict)
        else getattr(adventure, "status_effects", None)
    )
    if not raw and isinstance(entity_states, dict):
        snap = entity_states.get("__manifest_snapshot__")
        snap_adv = snap.get("adventure") if isinstance(snap, dict) else None
        if isinstance(snap_adv, dict):
            raw = snap_adv.get("status_effects")
    return build_status_catalog(raw)


def find_status_definition(
    catalog: Optional[dict[str, dict[str, Any]]],
    id_or_name: Any,
) -> Optional[dict[str, Any]]:
    """Finds a status definition by normalized ID first, then case-insensitive name."""
    if not catalog:
        return None
    eid = normalize_effect_id(id_or_name)
    if eid and eid in catalog:
        return catalog[eid]
    needle = str(id_or_name or "").strip().lower()
    if not needle:
        return None
    for defn in catalog.values():
        if str(defn.get("name", "")).strip().lower() == needle:
            return defn
    return None


def effect_id_of(entry: Any) -> str:
    """Returns canonical ``UPPER_SNAKE_CASE`` effect ID for a string or runtime dict."""
    if isinstance(entry, dict):
        return normalize_effect_id(entry.get("effect_id") or entry.get("id") or entry.get("name"))
    return normalize_effect_id(entry)


def effect_label_of(
    entry: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
) -> str:
    """Returns the human-readable label for a status entry."""
    eid = effect_id_of(entry)
    defn = catalog.get(eid) if catalog else None
    if defn and defn.get("name"):
        return str(defn["name"])
    if isinstance(entry, dict) and entry.get("name"):
        return str(entry["name"])
    if isinstance(entry, str) and entry.strip():
        return entry.strip()
    return eid.replace("_", " ").title()


def has_status_effect(
    status_list: Any,
    id_or_name: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
) -> bool:
    """Checks whether ``id_or_name`` matches any active status entry."""
    if not isinstance(status_list, list):
        return False
    defn = find_status_definition(catalog, id_or_name)
    target_id = defn["id"] if defn else normalize_effect_id(id_or_name)
    if not target_id:
        return False
    return any(effect_id_of(item) == target_id for item in status_list)


def normalize_active_entry(
    raw: Any,
    elapsed_ticks: int = 0,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
) -> Optional[dict[str, Any]]:
    """Normalizes a persisted string or dict status entry into the runtime dict shape."""
    if isinstance(raw, str):
        label = raw.strip()
        if not label:
            return None
        eid = normalize_effect_id(label)
        return {
            "effect_id": eid,
            "name": label,
            "stacks": 1,
            "applied_at_tick": int(elapsed_ticks),
            "next_tick_at": None,
            "expires_at_tick": None,
            "ticks_fired": 0,
            "max_ticks": None,
            "source_id": "legacy",
            "ad_hoc": True,
        }
    if not isinstance(raw, dict):
        return None
    eid = effect_id_of(raw)
    if not eid:
        return None
    defn = catalog.get(eid) if catalog else None
    entry = deepcopy(raw)
    entry["effect_id"] = eid
    entry.setdefault("stacks", 1)
    entry.setdefault("applied_at_tick", int(elapsed_ticks))
    entry.setdefault("next_tick_at", None)
    entry.setdefault("expires_at_tick", None)
    entry.setdefault("ticks_fired", 0)
    entry.setdefault("max_ticks", defn.get("max_ticks") if defn else None)
    entry.setdefault("source_id", "")
    return entry


def _build_new_entry(
    eid: str,
    raw_label: str,
    defn: Optional[dict[str, Any]],
    *,
    elapsed_ticks: int,
    duration_ticks: Optional[int],
    tick_interval_ticks: Optional[int],
    stacks: int,
    source_id: str,
) -> dict[str, Any]:
    eff_dur = (
        int(duration_ticks)
        if duration_ticks is not None
        else (defn.get("duration_ticks") if defn else None)
    )
    eff_iv = (
        int(tick_interval_ticks)
        if tick_interval_ticks is not None
        else (defn.get("tick_interval_ticks") if defn else None)
    )
    tick_mode = str(defn.get("tick_mode") or "time_ticks") if defn else "time_ticks"
    max_stacks = int(defn.get("max_stacks", 1)) if defn else max(1, int(stacks or 1))
    clamped_stacks = max(1, min(max_stacks, int(stacks or 1)))
    is_turns = tick_mode == "turns"
    next_tick = None if is_turns or not eff_iv or eff_iv <= 0 else int(elapsed_ticks) + int(eff_iv)
    expires_at = None if is_turns or eff_dur is None else int(elapsed_ticks) + max(0, int(eff_dur))
    entry: dict[str, Any] = {
        "effect_id": eid,
        "stacks": clamped_stacks,
        "applied_at_tick": int(elapsed_ticks),
        "next_tick_at": next_tick,
        "expires_at_tick": expires_at,
        "ticks_fired": 0,
        "max_ticks": defn.get("max_ticks") if defn else None,
        "source_id": str(source_id or ""),
    }
    if tick_interval_ticks is not None:
        entry["tick_interval_override"] = int(tick_interval_ticks)
    if duration_ticks is not None and is_turns:
        entry["duration_override"] = int(duration_ticks)
    if is_turns:
        entry["turns_elapsed"] = 0
    if not defn:
        entry["name"] = raw_label or eid.replace("_", " ").title()
        entry["ad_hoc"] = True
    return entry


def _update_existing_entry(
    cur: dict[str, Any],
    defn: Optional[dict[str, Any]],
    *,
    elapsed_ticks: int,
    duration_ticks: Optional[int],
    tick_interval_ticks: Optional[int],
    stacks: int,
    source_id: str,
) -> tuple[dict[str, Any], bool, int]:
    stacking = str(defn.get("stacking") or "refresh") if defn else "refresh"
    if stacking == "ignore":
        return cur, False, 0
    max_stacks = int(defn.get("max_stacks", 1)) if defn else max(1, int(cur.get("stacks", 1)))
    eff_dur = (
        int(duration_ticks)
        if duration_ticks is not None
        else (defn.get("duration_ticks") if defn else None)
    )
    eff_iv = (
        int(tick_interval_ticks)
        if tick_interval_ticks is not None
        else (defn.get("tick_interval_ticks") if defn else None)
    )
    tick_mode = str(defn.get("tick_mode") or "time_ticks") if defn else "time_ticks"
    updated = deepcopy(cur)
    added_stacks = 0
    if stacking == "stack":
        old_stacks = int(updated.get("stacks", 1) or 1)
        new_stacks = min(max_stacks, old_stacks + max(1, int(stacks or 1)))
        added_stacks = max(0, new_stacks - old_stacks)
        updated["stacks"] = new_stacks
    else:
        updated["ticks_fired"] = 0
        if tick_mode == "turns":
            updated["turns_elapsed"] = 0
    updated["applied_at_tick"] = int(elapsed_ticks)
    if source_id:
        updated["source_id"] = str(source_id)
    if tick_mode != "turns" and eff_dur is not None:
        updated["expires_at_tick"] = int(elapsed_ticks) + max(0, int(eff_dur))
    if tick_mode != "turns" and updated.get("next_tick_at") is None and eff_iv and eff_iv > 0:
        updated["next_tick_at"] = int(elapsed_ticks) + int(eff_iv)
    if duration_ticks is not None and tick_mode == "turns":
        updated["duration_override"] = int(duration_ticks)
    if tick_interval_ticks is not None:
        updated["tick_interval_override"] = int(tick_interval_ticks)
    return updated, True, added_stacks


def apply_status_effect(
    status_list: Any,
    effect_id_or_name: Any,
    *,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    elapsed_ticks: int = 0,
    duration_ticks: Optional[int] = None,
    tick_interval_ticks: Optional[int] = None,
    stacks: int = 1,
    source_id: str = "script",
) -> tuple[list[Any], dict[str, Any]]:
    """Applies or stacks/refreshes a status effect on ``status_list``."""
    items = list(status_list) if isinstance(status_list, list) else []
    raw_label = str(effect_id_or_name or "").strip()
    defn = find_status_definition(catalog, raw_label)
    eid = defn["id"] if defn else normalize_effect_id(raw_label)
    if not eid:
        return items, {"applied": False, "effect_id": "", "entry": None, "definition": None}

    match_idx = next((i for i, row in enumerate(items) if effect_id_of(row) == eid), None)
    if match_idx is None:
        entry = _build_new_entry(
            eid,
            raw_label,
            defn,
            elapsed_ticks=elapsed_ticks,
            duration_ticks=duration_ticks,
            tick_interval_ticks=tick_interval_ticks,
            stacks=stacks,
            source_id=source_id,
        )
        items.append(entry)
        return items, {
            "applied": True,
            "is_new": True,
            "stacks_added": int(entry["stacks"]),
            "effect_id": eid,
            "entry": entry,
            "definition": defn,
        }

    existing = normalize_active_entry(items[match_idx], elapsed_ticks, catalog) or {}
    updated, applied, added_stacks = _update_existing_entry(
        existing,
        defn,
        elapsed_ticks=elapsed_ticks,
        duration_ticks=duration_ticks,
        tick_interval_ticks=tick_interval_ticks,
        stacks=stacks,
        source_id=source_id,
    )
    if applied:
        items[match_idx] = updated
    return items, {
        "applied": applied,
        "is_new": False,
        "stacks_added": added_stacks,
        "effect_id": eid,
        "entry": updated,
        "definition": defn,
    }


def remove_status_effect(
    status_list: Any,
    effect_id_or_name: Any,
    *,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    elapsed_ticks: int = 0,
) -> tuple[list[Any], Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Removes the first matching status effect; returns ``(new_list, removed_entry, defn)``."""
    items = list(status_list) if isinstance(status_list, list) else []
    defn = find_status_definition(catalog, effect_id_or_name)
    target_id = defn["id"] if defn else normalize_effect_id(effect_id_or_name)
    if not target_id:
        return items, None, None
    for idx, row in enumerate(items):
        if effect_id_of(row) != target_id:
            continue
        removed_raw = items.pop(idx)
        entry = normalize_active_entry(removed_raw, elapsed_ticks, catalog)
        resolved_def = defn or (catalog.get(target_id) if catalog else None)
        return items, entry, resolved_def
    return items, None, None


def clear_status_effects(
    status_list: Any,
    *,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    category: Optional[str] = None,
    tag: Optional[str] = None,
    elapsed_ticks: int = 0,
) -> tuple[list[Any], list[tuple[dict[str, Any], Optional[dict[str, Any]]]]]:
    """Removes entries matching ``category`` and/or ``tag`` (None/all removes all)."""
    items = list(status_list) if isinstance(status_list, list) else []
    cat_filter = str(category or "").strip().lower()
    tag_filter = str(tag or "").strip().lower()
    clear_all = (not cat_filter or cat_filter == "all") and not tag_filter
    kept: list[Any] = []
    removed: list[tuple[dict[str, Any], Optional[dict[str, Any]]]] = []

    for row in items:
        eid = effect_id_of(row)
        defn = catalog.get(eid) if catalog else None
        if clear_all or _matches_filter(defn, cat_filter, tag_filter):
            entry = normalize_active_entry(row, elapsed_ticks, catalog)
            if entry is not None:
                removed.append((entry, defn))
        else:
            kept.append(row)
    return kept, removed


def _matches_filter(defn: Optional[dict[str, Any]], cat_filter: str, tag_filter: str) -> bool:
    eff_cat = str(defn.get("category", "")).strip().lower() if defn else ""
    eff_tags = {str(t).strip().lower() for t in (defn.get("cure_tags") or [])} if defn else set()
    cat_ok = not cat_filter or cat_filter in ("all", eff_cat)
    tag_ok = not tag_filter or tag_filter in eff_tags
    return cat_ok and tag_ok


def status_effect_script_scope(
    entry: dict[str, Any],
    catalog: Optional[dict[str, dict[str, Any]]],
    elapsed_ticks: int = 0,
) -> dict[str, Any]:
    """Builds the ``effect`` dictionary exposed to lifecycle scripts and ``tw.*.status_effects``."""
    eid = effect_id_of(entry)
    defn = catalog.get(eid) if catalog else None
    expires_at = entry.get("expires_at_tick")
    next_tick = entry.get("next_tick_at")
    return {
        "id": eid,
        "effect_id": eid,
        "name": effect_label_of(entry, catalog),
        "category": str(defn.get("category") or "debuff") if defn else "ad_hoc",
        "stacks": int(entry.get("stacks", 1) or 1),
        "applied_at_tick": int(entry.get("applied_at_tick", 0) or 0),
        "ticks_fired": int(entry.get("ticks_fired", 0) or 0),
        "max_ticks": entry.get("max_ticks"),
        "expires_at_tick": expires_at,
        "remaining_ticks": max(0, int(expires_at) - int(elapsed_ticks))
        if isinstance(expires_at, int)
        else None,
        "next_tick_at": next_tick,
        "next_tick_in": max(0, int(next_tick) - int(elapsed_ticks))
        if isinstance(next_tick, int)
        else None,
        "source_id": str(entry.get("source_id") or ""),
        "tick_mode": str(defn.get("tick_mode") or "time_ticks") if defn else "time_ticks",
    }


def collect_status_stat_modifiers(
    status_list: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, int]:
    """Sums RPG stat/AC modifiers across active manifest and legacy status effects."""
    totals: dict[str, int] = {key: 0 for key in STAT_MODIFIER_KEYS}
    if not isinstance(status_list, list):
        return totals
    for row in status_list:
        eid = effect_id_of(row)
        defn = catalog.get(eid) if catalog else None
        stacks = int(row.get("stacks", 1) or 1) if isinstance(row, dict) else 1
        mods = defn.get("stat_modifiers") if defn else None
        if not mods and isinstance(row, str):
            mods = LEGACY_STATUS_MODIFIERS.get(row)
        if not isinstance(mods, dict):
            continue
        for key in STAT_MODIFIER_KEYS:
            val = mods.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                totals[key] += int(val) * stacks
    return totals


def effective_status_interval(
    entry: dict[str, Any], defn: Optional[dict[str, Any]]
) -> Optional[int]:
    """Returns effective tick interval (per-instance override or manifest default)."""
    override = entry.get("tick_interval_override")
    if isinstance(override, int) and override > 0:
        return override
    val = defn.get("tick_interval_ticks") if defn else None
    return int(val) if isinstance(val, int) and val > 0 else None
