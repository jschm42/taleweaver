"""Stat rules: an adventure's limits for library heroes (spec section 5.3).

``character_selection.stat_rules``::

    {"attributes": {"min": 3, "max": 18}, "attribute_budget": 72,
     "hp": [60, 120], "stamina": [60, 100], "mana": [0, 300]}

Every part is optional. Clamping only ever builds an *effective* copy of a library sheet for one
session; the library character itself is never changed. Presets are authored for the adventure
and are not clamped.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.sheet import ATTRIBUTES, VITALS

_ATTRIBUTE_RANGE = (1, 99)
_VITAL_RANGE = (0, 9999)


def _int(raw: Any) -> Optional[int]:
    if isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _bounded(raw: Any, low: int, high: int) -> Optional[int]:
    value = _int(raw)
    return None if value is None else max(low, min(high, value))


def _range(raw: Any, low: int, high: int) -> Optional[list[int]]:
    """``[min, max]`` from a pair or ``{min, max}``; ``None`` when neither bound is set."""
    if isinstance(raw, dict):
        raw = [raw.get("min"), raw.get("max")]
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    lower, upper = _bounded(raw[0], low, high), _bounded(raw[1], low, high)
    if lower is None and upper is None:
        return None
    lower = low if lower is None else lower
    upper = high if upper is None else upper
    return [min(lower, upper), max(lower, upper)]


def normalize_stat_rules(raw: Any) -> Optional[dict[str, Any]]:
    """Clean stat rules, or ``None`` when the adventure sets no limit at all."""
    if not isinstance(raw, dict):
        return None
    rules: dict[str, Any] = {}
    attributes = _range(raw.get("attributes"), *_ATTRIBUTE_RANGE)
    if attributes:
        rules["attributes"] = {"min": attributes[0], "max": attributes[1]}
    budget = _bounded(raw.get("attribute_budget"), len(ATTRIBUTES), 99 * len(ATTRIBUTES))
    if budget is not None and _int(raw.get("attribute_budget")):
        rules["attribute_budget"] = budget
    for vital in VITALS:
        vital_range = _range(raw.get(vital), *_VITAL_RANGE)
        if vital_range:
            rules[vital] = vital_range
    return rules or None


def _apply_budget(sheet: dict[str, Any], budget: int, floor: int) -> None:
    """Scales the attributes down proportionally until their sum fits the budget."""
    total = sum(sheet[key] for key in ATTRIBUTES)
    if total <= budget:
        return
    for key in ATTRIBUTES:
        sheet[key] = max(floor, sheet[key] * budget // total)


def clamp_sheet(
    sheet: dict[str, Any], rules: Optional[dict[str, Any]]
) -> tuple[dict[str, Any], dict[str, int]]:
    """The effective sheet under ``rules`` and ``{field: original value}`` of what changed."""
    effective = dict(sheet)
    if not rules:
        return effective, {}
    limits = rules.get("attributes") or {}
    low, high = limits.get("min", _ATTRIBUTE_RANGE[0]), limits.get("max", _ATTRIBUTE_RANGE[1])
    for key in ATTRIBUTES:
        effective[key] = max(low, min(high, effective[key]))
    if rules.get("attribute_budget"):
        _apply_budget(effective, rules["attribute_budget"], low)
    for vital in VITALS:
        if rules.get(vital):
            effective[vital] = max(rules[vital][0], min(rules[vital][1], effective[vital]))
    changed = {key: sheet[key] for key in (*ATTRIBUTES, *VITALS) if effective[key] != sheet[key]}
    return effective, changed
