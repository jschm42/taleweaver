"""Where the starting items of the characters go when a session starts.

Every character has its own starting items, and every world item lives in exactly one place.
The chosen hero's items move into the player's inventory location; items that only other
characters (or the library kit) start with leave the session world when the author kept them
in the inventory location (moved to ``__DESTROYED__``), so they do not float around unowned.
"""

from __future__ import annotations

from typing import Any

from backend.engine.characters.character import character_item_ids, kit_item_ids

INVENTORY_LOCATION = "INVENTORY"
DESTROYED_LOCATION = "__DESTROYED__"


def roster_item_ids(characters: list[dict[str, Any]], selection: dict[str, Any]) -> set[str]:
    """Every item id a character or the library kit starts with."""
    ids = kit_item_ids(selection.get("library_kit") or {}, "inventory", "equipment")
    for character in characters:
        ids |= character_item_ids(character)
    return ids


def kit_overrides(
    chosen: set[str], roster_ids: set[str], template_entities: list[Any]
) -> dict[str, dict[str, Any]]:
    """Entity overrides for the session copy: chosen items into the inventory, others out."""
    objects = {
        str(ent.id): ent
        for ent in template_entities
        if getattr(ent, "id", None) and getattr(ent, "entity_type", None) == "OBJECT"
    }
    overrides: dict[str, dict[str, Any]] = {}
    for item_id in (roster_ids | chosen) & set(objects):
        in_inventory = objects[item_id].current_scene_id == INVENTORY_LOCATION
        if item_id in chosen and not in_inventory:
            overrides[item_id] = {"current_scene_id": INVENTORY_LOCATION, "is_in_inventory": True}
        elif item_id not in chosen and in_inventory:
            overrides[item_id] = {"current_scene_id": DESTROYED_LOCATION, "is_in_inventory": False}
    return overrides
