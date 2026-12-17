"""Structural validation checks for declarative status effects and consumable triggers."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.core.world_validation.context import (
    ValidationContext,
    entity_field,
    entity_id,
    finding,
)
from backend.engine.rules.status_effects import (
    NEGATIVE_CATEGORIES,
    STATUS_EFFECT_STACKING_MODES,
    STATUS_EFFECT_TICK_MODES,
    normalize_effect_id,
    normalize_id_list,
    normalize_tag_list,
)
from backend.schemas.validation import ValidationFinding

_SCRIPT_CURE_RX = re.compile(
    r"(?:remove_status_effect|cure_status_effect|clear_status_effects)\s*\(",
    re.IGNORECASE,
)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _status_effects(ctx: ValidationContext) -> list[dict[str, Any]]:
    raw = ctx.adventure.get("status_effects")
    if raw is None:
        raw = ctx.raw.get("status_effects")
    if raw is None and isinstance(ctx.adventure.get("original_manifest"), dict):
        raw = ctx.adventure["original_manifest"].get("status_effects")
    return [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


def _validate_definition_intervals(effect: dict[str, Any], eid: str) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    loc = f"status_effect:{eid}"
    checks = (
        ("tick_interval_ticks", 1, "tick_interval_ticks must be an integer >= 1."),
        ("duration_ticks", 0, "duration_ticks must be an integer >= 0."),
        ("max_ticks", 1, "max_ticks must be an integer >= 1."),
        ("max_stacks", 1, "max_stacks must be an integer >= 1."),
    )
    for field, minimum, msg in checks:
        val = effect.get(field)
        if val is not None and (not _is_int(val) or int(val) < minimum):
            findings.append(
                finding(
                    "error",
                    "status_effect_invalid_interval",
                    f"Status effect '{eid}': {msg}",
                    location=loc,
                    status_effect_id=eid,
                    field=field,
                )
            )
    tick_mode = str(effect.get("tick_mode") or "time_ticks").strip().lower()
    if tick_mode not in STATUS_EFFECT_TICK_MODES:
        findings.append(
            finding(
                "error",
                "status_effect_invalid_interval",
                f"Status effect '{eid}': tick_mode must be 'time_ticks' or 'turns'.",
                location=loc,
                status_effect_id=eid,
                field="tick_mode",
            )
        )
    stacking = str(effect.get("stacking") or "refresh").strip().lower()
    if stacking not in STATUS_EFFECT_STACKING_MODES:
        findings.append(
            finding(
                "error",
                "status_effect_invalid_interval",
                f"Status effect '{eid}': stacking must be 'refresh', 'stack', or 'ignore'.",
                location=loc,
                status_effect_id=eid,
                field="stacking",
            )
        )
    return findings


def check_status_effect_definitions(ctx: ValidationContext) -> list[ValidationFinding]:
    """Validate declarative status-effect IDs, names, intervals, and modes."""
    findings: list[ValidationFinding] = []
    seen: set[str] = set()
    for idx, effect in enumerate(_status_effects(ctx)):
        eid = normalize_effect_id(effect.get("id"))
        name = str(effect.get("name") or "").strip()
        if not eid or not name:
            loc = f"status_effect:{eid or idx}"
            findings.append(
                finding(
                    "error",
                    "status_effect_invalid_definition",
                    "Status effect definition requires both 'id' and 'name'.",
                    location=loc,
                    status_effect_id=eid or None,
                )
            )
            continue
        if eid in seen:
            findings.append(
                finding(
                    "error",
                    "status_effect_duplicate_id",
                    f"Duplicate status effect ID '{eid}'.",
                    location=f"status_effect:{eid}",
                    status_effect_id=eid,
                )
            )
            continue
        seen.add(eid)
        findings.extend(_validate_definition_intervals(effect, eid))
    return findings


def _entry_effect_id(entry: Any) -> str:
    if isinstance(entry, str):
        return normalize_effect_id(entry)
    if isinstance(entry, dict):
        return normalize_effect_id(entry.get("effect_id") or entry.get("id"))
    return ""


def _validate_apply_entry_overrides(
    entry: dict[str, Any], eid: str, target_id: str
) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    loc = f"entity:{eid}"
    checks = (
        ("tick_interval_ticks", 1, "tick_interval_ticks must be >= 1."),
        ("duration_ticks", 0, "duration_ticks must be >= 0."),
        ("stacks", 1, "stacks must be >= 1."),
    )
    for field, minimum, msg in checks:
        val = entry.get(field)
        if val is not None and (not _is_int(val) or int(val) < minimum):
            findings.append(
                finding(
                    "error",
                    "status_effect_invalid_interval",
                    f"Consumable '{eid}' status entry '{target_id}': {msg}",
                    location=loc,
                    entity_id=eid,
                    effect_id=target_id,
                    field=field,
                )
            )
    chance = entry.get("chance")
    if chance is not None and (not _is_number(chance) or not 0.0 <= float(chance) <= 1.0):
        findings.append(
            finding(
                "error",
                "status_effect_invalid_interval",
                f"Consumable '{eid}' status entry '{target_id}': chance must be between 0.0 and 1.0.",
                location=loc,
                entity_id=eid,
                effect_id=target_id,
                field="chance",
            )
        )
    return findings


def _check_object_apply_entries(
    obj: dict[str, Any], eid: str, defined_ids: set[str]
) -> list[ValidationFinding]:
    entries = entity_field(obj, "apply_status_effects")
    if not isinstance(entries, list):
        return []
    findings: list[ValidationFinding] = []
    for entry in entries:
        target_id = _entry_effect_id(entry)
        if not target_id or target_id not in defined_ids:
            findings.append(
                finding(
                    "error",
                    "consumable_unknown_status_effect",
                    f"Consumable '{eid}' references unknown status effect '{target_id or '?'}' in apply_status_effects.",
                    location=f"entity:{eid}",
                    entity_id=eid,
                    effect_id=target_id or None,
                )
            )
            continue
        if isinstance(entry, dict):
            findings.extend(_validate_apply_entry_overrides(entry, eid, target_id))
    return findings


def _check_object_cure_ids(
    obj: dict[str, Any], eid: str, defined_ids: set[str]
) -> list[ValidationFinding]:
    raw_cures = entity_field(obj, "cure_status_effects")
    if not isinstance(raw_cures, list):
        return []
    findings: list[ValidationFinding] = []
    for target_id in normalize_id_list(raw_cures):
        if target_id not in defined_ids:
            findings.append(
                finding(
                    "error",
                    "consumable_unknown_status_effect",
                    f"Consumable '{eid}' references unknown status effect '{target_id}' in cure_status_effects.",
                    location=f"entity:{eid}",
                    entity_id=eid,
                    effect_id=target_id,
                )
            )
    return findings


def check_consumable_status_references(ctx: ValidationContext) -> list[ValidationFinding]:
    """Ensure consumable apply/cure status references point to defined adventure status effects."""
    defined_ids = {eid for e in _status_effects(ctx) if (eid := normalize_effect_id(e.get("id")))}
    findings: list[ValidationFinding] = []
    for obj in ctx.entities_of("OBJECT"):
        eid = entity_id(obj) or "?"
        findings.extend(_check_object_apply_entries(obj, eid, defined_ids))
        findings.extend(_check_object_cure_ids(obj, eid, defined_ids))
    return findings


def _collect_cure_coverage(ctx: ValidationContext) -> tuple[set[str], set[str], set[str]]:
    cured_ids: set[str] = set()
    cured_categories: set[str] = set()
    cured_tags: set[str] = set()
    for obj in ctx.entities_of("OBJECT"):
        cured_ids.update(normalize_id_list(entity_field(obj, "cure_status_effects")))
        cured_categories.update(normalize_tag_list(entity_field(obj, "cure_categories")))
        cured_tags.update(normalize_tag_list(entity_field(obj, "cure_tags")))
    return cured_ids, cured_categories, cured_tags


def check_uncureable_status_effects(ctx: ValidationContext) -> list[ValidationFinding]:
    """Warn when a persistent negative status effect has no consumable or script cure path."""
    effects = _status_effects(ctx)
    if not effects:
        return []
    cured_ids, cured_categories, cured_tags = _collect_cure_coverage(ctx)
    has_script_cure = bool(_SCRIPT_CURE_RX.search(json.dumps(ctx.raw, default=str)))
    findings: list[ValidationFinding] = []
    for effect in effects:
        eid = normalize_effect_id(effect.get("id"))
        if not eid:
            continue
        category = str(effect.get("category") or "debuff").strip().lower()
        is_persistent = effect.get("duration_ticks") is None and effect.get("max_ticks") is None
        if category not in NEGATIVE_CATEGORIES or not is_persistent:
            continue
        effect_tags = set(normalize_tag_list(effect.get("cure_tags")))
        is_cured = (
            has_script_cure
            or eid in cured_ids
            or category in cured_categories
            or "all" in cured_categories
            or bool(effect_tags & cured_tags)
        )
        if is_cured:
            continue
        findings.append(
            finding(
                "warn",
                "status_effect_uncureable_warning",
                f"Negative persistent status effect '{eid}' has no cure consumable or script.",
                location=f"status_effect:{eid}",
                status_effect_id=eid,
            )
        )
    return findings
