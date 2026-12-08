"""Item dicts built from item rows, as the character sheet and the combat views show them."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.item_logic import get_item_slot

_STAT_KEYS = ("strength", "dexterity", "intelligence", "wisdom", "charisma", "armor_class")
_STAT_MODIFIERS = tuple(f"stat_modifier_{key}" for key in _STAT_KEYS)


def as_int(*candidates: Any) -> Optional[int]:
    """The first candidate that converts to int, else None."""
    for candidate in candidates:
        if candidate is None:
            continue
        try:
            return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _as_str(*candidates: Any) -> Optional[str]:
    return next((c.strip() for c in candidates if isinstance(c, str) and c.strip()), None)


def _entity_slot(entity: Any) -> Any:
    wearable = entity.wearable_slots
    if isinstance(wearable, list) and wearable:
        return wearable[0]
    if isinstance(wearable, str):
        return wearable
    return get_item_slot(entity.name or "", entity.item_type or "PICKABLE")


def entity_to_item_dict(entity: Any) -> dict[str, Any]:
    """Minimal item dict from a ``WorldEntity`` row for character sheet display."""
    metadata: dict[str, Any] = dict(entity.metadata_json or {})
    raw_effects = metadata.get("effects")
    effects: dict[str, Any] = raw_effects if isinstance(raw_effects, dict) else {}
    wearables: Any = entity.wearable_slots or []
    if isinstance(wearables, str):
        wearables = [wearables]
    return {
        "id": entity.id,
        "name": entity.name,
        "description": entity.description,
        "image_url": entity.image_url,
        "item_type": entity.item_type or "PICKABLE",
        "slot": _entity_slot(entity),
        "wearable_slots": list(wearables),
        "metadata_json": dict(metadata),
        **{field: as_int(getattr(entity, field)) for field in _STAT_MODIFIERS},
        "hp_change": as_int(metadata.get("hp_change"), effects.get("hp")),
        "stamina_change": as_int(metadata.get("stamina_change"), effects.get("stamina")),
        "mana_change": as_int(metadata.get("mana_change"), effects.get("mana")),
        "damage_dice": _as_str(metadata.get("damage_dice")),
        "weapon_cost_type": _as_str(metadata.get("weapon_cost_type")),
        "weapon_cost_value": as_int(metadata.get("weapon_cost_value")),
    }
