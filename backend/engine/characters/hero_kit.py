"""The starting kit's tag extras.

The default kit is the template avatar's inventory and equipment. An extra adds items for heroes
with its tag: inventory items are appended, an equipment item only fills a free slot. Items are
added as bare ids; the session start expands them from the template entities.

Every world item lives in exactly one place, so kit-extra items the chosen hero does not get are
taken out of the session world when the author kept them in the player's inventory location,
and granted items placed elsewhere move into the inventory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.engine.rules.item_logic import normalize_equipment_keys

INVENTORY_LOCATION = "INVENTORY"
DESTROYED_LOCATION = "__DESTROYED__"


@dataclass
class KitResult:
    granted: set[str] = field(default_factory=set)
    entity_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)


def hero_tags(avatar: Any) -> list[str]:
    tags = (getattr(avatar, "stats", None) or {}).get("tags")
    return [str(tag) for tag in tags] if isinstance(tags, list) else []


def _item_id(item: Any) -> Any:
    return item.get("id") if isinstance(item, dict) else item


def _held_ids(avatar: Any) -> set[str]:
    held = {_item_id(item) for item in (avatar.inventory or [])}
    held |= {_item_id(item) for item in (avatar.equipment or {}).values() if item}
    return {str(item_id) for item_id in held if item_id}


def _grant_extra(
    avatar: Any, extra: dict[str, Any], objects: dict[str, Any], held: set[str]
) -> set[str]:
    granted: set[str] = set()
    inventory = list(avatar.inventory or [])
    for item_id in (i for i in extra["inventory"] if i in objects and i not in held):
        inventory.append(item_id)
        held.add(item_id)
        granted.add(item_id)
    equipment = normalize_equipment_keys(avatar.equipment)
    for slot, item_id in extra["equipment"].items():
        if equipment.get(slot) or item_id not in objects or item_id in held:
            continue
        equipment[slot] = item_id
        held.add(item_id)
        granted.add(item_id)
    avatar.inventory = inventory
    avatar.equipment = equipment
    return granted


def extra_item_ids(extras: list[dict[str, Any]]) -> set[str]:
    """Every item id the tag extras name (inventory and equipment)."""
    ids: set[str] = set()
    for extra in extras:
        ids.update(extra["inventory"])
        ids.update(extra["equipment"].values())
    return ids


def _overrides(
    extras: list[dict[str, Any]], granted: set[str], objects: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    overrides: dict[str, dict[str, Any]] = {}
    for item_id in extra_item_ids(extras) & set(objects):
        in_inventory = objects[item_id].current_scene_id == INVENTORY_LOCATION
        if item_id in granted and not in_inventory:
            overrides[item_id] = {"current_scene_id": INVENTORY_LOCATION, "is_in_inventory": True}
        elif item_id not in granted and in_inventory:
            overrides[item_id] = {"current_scene_id": DESTROYED_LOCATION, "is_in_inventory": False}
    return overrides


def apply_kit_extras(
    avatar: Any, extras: list[dict[str, Any]], template_entities: list[Any]
) -> KitResult:
    """Adds the extras matching the hero's tags; returns granted ids and entity overrides."""
    objects = {
        str(ent.id): ent
        for ent in template_entities
        if getattr(ent, "id", None) and getattr(ent, "entity_type", None) == "OBJECT"
    }
    tags = set(hero_tags(avatar))
    held = _held_ids(avatar)
    result = KitResult()
    for extra in (e for e in extras if e["tag"] in tags):
        result.granted |= _grant_extra(avatar, extra, objects, held)
    # Items of the default kit are never touched, even when an extra names them too.
    default_ids = held - result.granted
    result.entity_overrides = {
        item_id: values
        for item_id, values in _overrides(extras, result.granted, objects).items()
        if item_id not in default_ids
    }
    return result
