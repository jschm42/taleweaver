"""Declarative status-effect definitions and consumable trigger schemas/normalizers (format 1.7.0)."""

from __future__ import annotations

from typing import Any, Literal, Optional, TypeGuard

from pydantic import BaseModel, Field

STATUS_EFFECT_CATEGORIES: tuple[str, ...] = (
    "poison",
    "disease",
    "ailment",
    "need",
    "buff",
    "debuff",
    "curse",
)
NEGATIVE_CATEGORIES: frozenset[str] = frozenset(
    {"poison", "disease", "ailment", "need", "debuff", "curse"}
)
STATUS_EFFECT_TICK_MODES: tuple[str, ...] = ("time_ticks", "turns")
STATUS_EFFECT_STACKING_MODES: tuple[str, ...] = ("refresh", "stack", "ignore")
STATUS_EFFECT_SCRIPT_FIELDS: tuple[str, ...] = (
    "on_apply_script",
    "on_tick_script",
    "on_expire_script",
    "on_cure_script",
)
CONSUMABLE_STATUS_LIST_FIELDS: tuple[str, ...] = (
    "apply_status_effects",
    "cure_status_effects",
    "cure_categories",
    "cure_tags",
)
CONSUMABLE_SCRIPT_FIELDS: tuple[str, ...] = ("on_consume_script", "on_consume_text")
CONSUMABLE_STATUS_FIELDS: tuple[str, ...] = (
    *CONSUMABLE_STATUS_LIST_FIELDS,
    *CONSUMABLE_SCRIPT_FIELDS,
)
RESOURCE_EFFECT_KEYS: tuple[str, ...] = ("hp", "stamina", "mana")
STAT_MODIFIER_KEYS: tuple[str, ...] = (
    "strength",
    "dexterity",
    "intelligence",
    "wisdom",
    "charisma",
    "armor_class",
)
MAX_STATUS_EFFECTS = 100


class ConsumableApplyStatusDef(BaseModel):
    """One status effect applied when consuming an item."""

    effect_id: str
    duration_ticks: Optional[int] = None
    tick_interval_ticks: Optional[int] = None
    stacks: int = 1
    chance: float = 1.0


class StatusEffectDef(BaseModel):
    """Adventure-wide declarative status effect definition (manifest 1.7.0)."""

    id: str
    name: str
    description: str = ""
    category: str = "debuff"
    icon: str = ""
    color: str = ""
    duration_ticks: Optional[int] = None
    tick_interval_ticks: Optional[int] = None
    max_ticks: Optional[int] = None
    tick_mode: Literal["time_ticks", "turns"] = "time_ticks"
    stacking: Literal["refresh", "stack", "ignore"] = "refresh"
    max_stacks: int = 1
    on_apply_effects: Optional[dict[str, int | str]] = None
    tick_effects: Optional[dict[str, int | str]] = None
    stat_modifiers: Optional[dict[str, int]] = None
    cure_tags: list[str] = Field(default_factory=list)
    gm_narration_hint: str = ""
    on_apply_script: str = ""
    on_tick_script: str = ""
    on_expire_script: str = ""
    on_cure_script: str = ""


def _is_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def normalize_effect_id(raw: Any) -> str:
    """Normalizes an effect ID to ``UPPER_SNAKE_CASE``."""
    return str(raw or "").strip().replace("-", "_").replace(" ", "_").upper()


def normalize_tag_list(raw: Any) -> list[str]:
    """Normalizes a list of tags/categories (stripped, lowercased, deduplicated)."""
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in raw:
        tag = str(item or "").strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def normalize_id_list(raw: Any) -> list[str]:
    """Normalizes a list of effect IDs (``UPPER_SNAKE_CASE``, deduplicated)."""
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in raw:
        eid = normalize_effect_id(item)
        if eid and eid not in seen:
            seen.add(eid)
            result.append(eid)
    return result


def normalize_resource_effects(raw: Any) -> Optional[dict[str, int | str]]:
    """Normalizes ``{hp, stamina, mana}`` deltas (int or dice formula string)."""
    if not isinstance(raw, dict):
        return None
    out: dict[str, int | str] = {}
    for key in RESOURCE_EFFECT_KEYS:
        val = raw.get(key)
        if _is_int(val):
            out[key] = int(val)
        elif isinstance(val, str) and val.strip():
            out[key] = val.strip()
    return out or None


def normalize_stat_modifiers(raw: Any) -> Optional[dict[str, int]]:
    """Normalizes temporary RPG stat/AC modifiers."""
    if not isinstance(raw, dict):
        return None
    out: dict[str, int] = {}
    for key in STAT_MODIFIER_KEYS:
        val = raw.get(key)
        if _is_int(val):
            out[key] = int(val)
    return out or None


def _preserve_optional_int(raw: Any, default: Optional[int] = None) -> Any:
    """Keeps integers (and invalid non-None values) un-clamped for structural validation."""
    if raw is None:
        return default
    if _is_int(raw):
        return int(raw)
    return raw


def normalize_status_effect_def(raw: Any) -> Optional[dict[str, Any]]:
    """Normalizes one declarative status effect definition without hiding invalid intervals."""
    if not isinstance(raw, dict):
        return None
    eid = normalize_effect_id(raw.get("id"))
    if not eid:
        return None
    name = str(raw.get("name") or "").strip() or eid.replace("_", " ").title()
    category = str(raw.get("category") or "debuff").strip().lower() or "debuff"
    tick_mode = str(raw.get("tick_mode") or "time_ticks").strip().lower() or "time_ticks"
    stacking = str(raw.get("stacking") or "refresh").strip().lower() or "refresh"
    return {
        "id": eid,
        "name": name,
        "description": str(raw.get("description") or "").strip(),
        "category": category,
        "icon": str(raw.get("icon") or "").strip(),
        "color": str(raw.get("color") or "").strip(),
        "duration_ticks": _preserve_optional_int(raw.get("duration_ticks")),
        "tick_interval_ticks": _preserve_optional_int(raw.get("tick_interval_ticks")),
        "max_ticks": _preserve_optional_int(raw.get("max_ticks")),
        "tick_mode": tick_mode,
        "stacking": stacking,
        "max_stacks": _preserve_optional_int(raw.get("max_stacks"), default=1),
        "on_apply_effects": normalize_resource_effects(raw.get("on_apply_effects")),
        "tick_effects": normalize_resource_effects(raw.get("tick_effects")),
        "stat_modifiers": normalize_stat_modifiers(raw.get("stat_modifiers")),
        "cure_tags": normalize_tag_list(raw.get("cure_tags")),
        "gm_narration_hint": str(raw.get("gm_narration_hint") or "").strip(),
        **{field: str(raw.get(field) or "") for field in STATUS_EFFECT_SCRIPT_FIELDS},
    }


def normalize_status_effects(raw: Any) -> list[dict[str, Any]]:
    """Normalizes the manifest's ``status_effects`` catalog (deduplicated, capped)."""
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in raw:
        normalized = normalize_status_effect_def(item)
        if not normalized or normalized["id"] in seen:
            continue
        seen.add(normalized["id"])
        result.append(normalized)
        if len(result) >= MAX_STATUS_EFFECTS:
            break
    return result


def normalize_consumable_apply_entry(raw: Any) -> Optional[dict[str, Any]]:
    """Normalizes one ``apply_status_effects`` entry (dict or shorthand effect ID)."""
    if isinstance(raw, str):
        eid = normalize_effect_id(raw)
        return {"effect_id": eid, "stacks": 1, "chance": 1.0} if eid else None
    if not isinstance(raw, dict):
        return None
    eid = normalize_effect_id(raw.get("effect_id") or raw.get("id"))
    if not eid:
        return None
    entry: dict[str, Any] = {"effect_id": eid}
    if raw.get("duration_ticks") is not None:
        entry["duration_ticks"] = _preserve_optional_int(raw.get("duration_ticks"))
    if raw.get("tick_interval_ticks") is not None:
        entry["tick_interval_ticks"] = _preserve_optional_int(raw.get("tick_interval_ticks"))
    stacks = raw.get("stacks", 1)
    entry["stacks"] = int(stacks) if _is_int(stacks) else stacks
    chance = raw.get("chance", 1.0)
    entry["chance"] = float(chance) if _is_number(chance) else chance
    return entry


def normalize_consumable_apply_list(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    entries = [normalize_consumable_apply_entry(item) for item in raw]
    return [entry for entry in entries if entry is not None]


def _pick_field(source: dict[str, Any], metadata: dict[str, Any], key: str) -> Any:
    if key in source and source[key] is not None:
        return source[key]
    return metadata.get(key)


def extract_consumable_status_fields(
    source: dict[str, Any], metadata: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Reads and normalizes all consumable status trigger fields from an object or its metadata."""
    meta = metadata if isinstance(metadata, dict) else {}
    return {
        "apply_status_effects": normalize_consumable_apply_list(
            _pick_field(source, meta, "apply_status_effects")
        ),
        "cure_status_effects": normalize_id_list(_pick_field(source, meta, "cure_status_effects")),
        "cure_categories": normalize_tag_list(_pick_field(source, meta, "cure_categories")),
        "cure_tags": normalize_tag_list(_pick_field(source, meta, "cure_tags")),
        "on_consume_script": str(_pick_field(source, meta, "on_consume_script") or ""),
        "on_consume_text": str(_pick_field(source, meta, "on_consume_text") or ""),
    }
