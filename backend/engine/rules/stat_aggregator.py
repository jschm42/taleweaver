from typing import Any, Optional

from backend.engine.rules.status_effect_runtime import (
    effect_id_of,
)
from backend.models.avatar import Avatar

# A static map defining standard status effect modifiers for stats.
STATUS_MODIFIERS = {
    "Weakened": {"strength": -2},
    "Poisoned": {"constitution": -1, "strength": -1},
    "Enraged": {"strength": +3, "intelligence": -2},
    "Blessed": {"intelligence": +2, "dexterity": +1},
}


# Short and long stat names in avatar.stats that override the baseline columns.
_STAT_NAME_MAP = {
    "str": "strength",
    "strength": "strength",
    "dex": "dexterity",
    "dexterity": "dexterity",
    "int": "intelligence",
    "intelligence": "intelligence",
    "wis": "wisdom",
    "wisdom": "wisdom",
    "cha": "charisma",
    "charisma": "charisma",
    "ac": "armor_class",
    "armor_class": "armor_class",
}


def _apply_stat_overrides(total_stats: dict, stats: dict) -> None:
    """Apply avatar.stats values; core stat names overwrite the baseline columns."""
    for k, v in stats.items():
        total_stats[_STAT_NAME_MAP.get(k.lower(), k)] = v


def _apply_item_modifiers(total_stats: dict, item: dict) -> None:
    """Add the stat modifiers of one equipped item."""
    # Handle legacy 'stat_modifiers' dict
    for stat, value in (item.get("stat_modifiers") or {}).items():
        total_stats[stat] = total_stats.get(stat, 0) + value

    # Handle flat fields (stat_modifier_strength, etc.)
    for stat_key in total_stats:
        value = item.get(f"stat_modifier_{stat_key}")
        if value is not None:
            total_stats[stat_key] += value


def _apply_entry_status_modifiers(
    total_stats: dict[str, Any],
    entry: Any,
    status_catalog: Optional[dict[str, dict[str, Any]]],
) -> None:
    eid = effect_id_of(entry)
    defn = status_catalog.get(eid) if status_catalog else None
    stacks = int(entry.get("stacks", 1) or 1) if isinstance(entry, dict) else 1
    mods = defn.get("stat_modifiers") if defn else None
    if not mods and isinstance(entry, dict) and isinstance(entry.get("stat_modifiers"), dict):
        mods = entry["stat_modifiers"]
    if not mods and isinstance(entry, str):
        mods = STATUS_MODIFIERS.get(entry)
    if not isinstance(mods, dict):
        return
    for stat, value in mods.items():
        if isinstance(value, int) and not isinstance(value, bool):
            total_stats[stat] = total_stats.get(stat, 0) + int(value) * stacks


def calculate_total_stats(
    avatar: Avatar,
    status_catalog: Optional[dict[str, dict[str, Any]]] = None,
) -> dict:
    """
    Computes total O(1) representation of the Avatar's stats.
    Base Stats + Equipment Modifiers + Status Effects.
    """
    # Start with base stats from the avatar columns
    total_stats: dict[str, Any] = {
        "strength": avatar.strength,
        "dexterity": avatar.dexterity,
        "intelligence": avatar.intelligence,
        "wisdom": avatar.wisdom,
        "charisma": avatar.charisma,
        "armor_class": avatar.armor_class,
    }

    # If avatar.stats contains additional/override values, apply them
    if avatar.stats:
        _apply_stat_overrides(total_stats, avatar.stats)

    # 1. Add Equipment modifiers
    equipment = avatar.equipment or {}
    for item in equipment.values():
        if item and isinstance(item, dict):
            _apply_item_modifiers(total_stats, item)

    # 2. Add Status Effect modifiers
    for status in avatar.status_effects or []:
        _apply_entry_status_modifiers(total_stats, status, status_catalog)

    return total_stats
