"""Item dicts built from item rows, as the character sheet and the combat views show them."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.interaction.switch_states import has_switch_config
from backend.engine.rules.item_logic import get_item_slot
from backend.engine.rules.item_resources import effective_resource_view
from backend.engine.rules.item_stacks import stack_view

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


def resolve_cloned_from(item_id: str, entity_states: dict[str, Any]) -> Optional[str]:
    """Follows ``cloned_from`` links in ``entity_states`` to the original entity ID."""
    seen: set[str] = set()
    current = item_id
    origin: Optional[str] = None
    while current and current not in seen:
        seen.add(current)
        override = entity_states.get(current)
        parent = (
            str(override.get("cloned_from") or "").strip() if isinstance(override, dict) else ""
        )
        if not parent:
            break
        origin = parent
        current = parent
    return origin


def with_live_item_state(
    item: dict[str, Any], entity_states: dict[str, Any], inventory: Any = None
) -> dict[str, Any]:
    """Carried and equipped items show live session switch, resource, and clone origin state.

    ``inventory`` is everything the owner carries, for resources that are a stack item.
    """
    resource_view = effective_resource_view(item, entity_states, inventory)
    if resource_view is not None:
        item["resource"] = resource_view
    stack = stack_view(item, entity_states)
    if stack is not None:
        item["stack"] = stack
    item_id = str(item.get("id") or "")
    origin = resolve_cloned_from(item_id, entity_states)
    if origin:
        item["cloned_from"] = origin
    override = entity_states.get(item_id)
    if not isinstance(override, dict):
        return item
    if override.get("switch_state"):
        item["switch_state"] = override["switch_state"]
    if not has_switch_config(item):
        return item
    if isinstance(override.get("disabled_switch_states"), list):
        item["disabled_switch_states"] = override["disabled_switch_states"]
    if "switch_status_text" in override:
        item["switch_status_text"] = str(override.get("switch_status_text") or "")
    return item
