"""Unified consumable resolution pipeline shared by `/consume` and `npc.consume()`."""

from __future__ import annotations

import random
from copy import deepcopy
from typing import Any, Optional

from backend.engine.rules.consumable_effects import RESOURCE_LABELS, RESOURCES, consumable_deltas
from backend.engine.rules.status_effect_runtime import (
    _get_field,
    _set_field,
    apply_resource_deltas,
    apply_status_effect,
    clear_status_effects,
    effect_id_of,
    effect_label_of,
    remove_status_effect,
)
from backend.engine.rules.status_effects import normalize_id_list, normalize_tag_list


def _merge_delta_maps(dst: dict[str, int], src: dict[str, int]) -> None:
    for key, val in src.items():
        if val:
            dst[key] = dst.get(key, 0) + int(val)


def extract_consumable_triggers(item: dict[str, Any]) -> dict[str, Any]:
    """Reads declarative status-effect triggers and scripts from an item or ``metadata_json``."""
    raw_meta = item.get("metadata_json")
    meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}

    def _pick(key: str, default: Any) -> Any:
        if key in item and item[key] is not None:
            return item[key]
        if key in meta and meta[key] is not None:
            return meta[key]
        return default

    raw_apply = _pick("apply_status_effects", [])
    return {
        "apply_status_effects": list(raw_apply) if isinstance(raw_apply, list) else [],
        "cure_status_effects": normalize_id_list(_pick("cure_status_effects", [])),
        "cure_categories": normalize_tag_list(_pick("cure_categories", [])),
        "cure_tags": normalize_tag_list(_pick("cure_tags", [])),
        "on_consume_script": str(_pick("on_consume_script", "") or "").strip(),
        "on_consume_text": str(_pick("on_consume_text", "") or "").strip(),
    }


def _collect_cures(
    status_list: list[Any],
    triggers: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    elapsed_ticks: int,
) -> tuple[list[Any], list[str], list[tuple[str, dict[str, Any]]]]:
    cured_ids: set[str] = set()
    cured_labels: list[str] = []
    cured_scripts: list[tuple[str, dict[str, Any]]] = []

    def _record(entry: dict[str, Any], defn: Optional[dict[str, Any]]) -> None:
        eid = effect_id_of(entry)
        if eid in cured_ids:
            return
        cured_ids.add(eid)
        cured_labels.append(effect_label_of(entry, catalog))
        script = str(defn.get("on_cure_script") or "").strip() if defn else ""
        if script:
            cured_scripts.append((script, entry))

    cur = list(status_list)
    for eid in triggers["cure_status_effects"]:
        cur, rem_entry, rem_defn = remove_status_effect(
            cur, eid, catalog=catalog, elapsed_ticks=elapsed_ticks
        )
        if rem_entry is not None:
            _record(rem_entry, rem_defn)

    for category in triggers["cure_categories"]:
        cur, removed = clear_status_effects(
            cur, catalog=catalog, category=category, elapsed_ticks=elapsed_ticks
        )
        for rem_entry, rem_defn in removed:
            _record(rem_entry, rem_defn)

    for tag in triggers["cure_tags"]:
        cur, removed = clear_status_effects(
            cur, catalog=catalog, tag=tag, elapsed_ticks=elapsed_ticks
        )
        for rem_entry, rem_defn in removed:
            _record(rem_entry, rem_defn)

    return cur, cured_labels, cured_scripts


def _apply_consumable_statuses(
    target: Any,
    status_list: list[Any],
    triggers: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    *,
    elapsed_ticks: int,
    source_id: str,
    rng: Any,
    actual_deltas: dict[str, int],
) -> tuple[list[Any], list[str], list[dict[str, Any]]]:
    cur = list(status_list)
    applied_labels: list[str] = []
    applied_infos: list[dict[str, Any]] = []

    for spec in triggers["apply_status_effects"]:
        if not isinstance(spec, dict):
            continue
        eid = str(spec.get("effect_id") or "").strip()
        if not eid:
            continue
        chance = float(spec.get("chance", 1.0) if spec.get("chance") is not None else 1.0)
        if chance <= 0.0 or (chance < 1.0 and rng.random() > chance):
            continue
        cur, info = apply_status_effect(
            cur,
            eid,
            catalog=catalog,
            elapsed_ticks=elapsed_ticks,
            duration_ticks=spec.get("duration_ticks"),
            tick_interval_ticks=spec.get("tick_interval_ticks"),
            stacks=int(spec.get("stacks") or 1),
            source_id=source_id,
        )
        if not info.get("applied"):
            continue
        defn = info.get("definition")
        stacks_added = int(info.get("stacks_added", 0) or 0)
        if isinstance(defn, dict) and stacks_added > 0 and defn.get("on_apply_effects"):
            effect_deltas, _ = apply_resource_deltas(
                target, defn["on_apply_effects"], stacks=stacks_added
            )
            _merge_delta_maps(actual_deltas, effect_deltas)
            info["effects_applied"] = True
        applied_labels.append(effect_label_of(info["entry"], catalog))
        applied_infos.append(info)

    return cur, applied_labels, applied_infos


def resolve_consumable_effects(
    target: Any,
    item: dict[str, Any],
    *,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    elapsed_ticks: int = 0,
    rng: Optional[Any] = None,
) -> dict[str, Any]:
    """Applies a consumable item to ``target`` (Avatar or NPC dict): vitals, cures, and statuses."""
    resolved_catalog = catalog or {}
    base_deltas = consumable_deltas(item)
    actual_deltas, _ = apply_resource_deltas(target, base_deltas)

    raw_before = list(_get_field(target, "status_effects", None) or [])
    before_snapshot = deepcopy(raw_before)
    triggers = extract_consumable_triggers(item)
    cur, cured_labels, cured_scripts = _collect_cures(
        raw_before, triggers, resolved_catalog, elapsed_ticks
    )
    source_id = str(item.get("id") or item.get("name") or "consumable")
    cur, applied_labels, applied_infos = _apply_consumable_statuses(
        target,
        cur,
        triggers,
        resolved_catalog,
        elapsed_ticks=elapsed_ticks,
        source_id=source_id,
        rng=rng or random,
        actual_deltas=actual_deltas,
    )
    status_changed = cur != before_snapshot
    if status_changed:
        _set_field(target, "status_effects", cur)

    return {
        "deltas": base_deltas,
        "actual_deltas": actual_deltas,
        "cured_labels": cured_labels,
        "applied_labels": applied_labels,
        "cured_scripts": cured_scripts,
        "applied_infos": applied_infos,
        "on_consume_script": triggers["on_consume_script"],
        "on_consume_text": triggers["on_consume_text"],
        "status_changed": status_changed,
    }


def format_consume_summary(actor_name: str, item_name: str, result: dict[str, Any]) -> str:
    """Formats the player-facing system summary for ``/consume``."""
    deltas = result.get("deltas") or {}
    gained = [f"+{deltas[k]} {RESOURCE_LABELS[k]}" for k in RESOURCES if deltas.get(k, 0) > 0]
    lost = [f"{deltas[k]} {RESOURCE_LABELS[k]}" for k in RESOURCES if deltas.get(k, 0) < 0]
    parts = [f"{actor_name} uses {item_name}."]
    if gained:
        parts.append(f"You gain: {', '.join(gained)}.")
    if lost:
        parts.append(f"You lose: {', '.join(lost)}.")
    cured = result.get("cured_labels") or []
    if cured:
        parts.append(f"Cured: {', '.join(cured)}.")
    applied = result.get("applied_labels") or []
    if applied:
        parts.append(f"Applied: {', '.join(applied)}.")
    return " ".join(parts)
