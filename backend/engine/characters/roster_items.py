"""Item references across the whole roster: every character's kit and the library kit.

The editor calls these when an item leaves the inventory location (placed in a scene, deleted)
or gets a new id, so no character keeps starting with an item that is gone or renamed.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.roster import ensure_roster
from backend.engine.characters.storage import store_roster

ItemMap = Callable[[str], Optional[str]]


def _map_kit(inventory: list[Any], equipment: dict[str, Any], mapper: ItemMap) -> tuple:
    new_inventory = [new for new in (mapper(str(i)) for i in inventory) if new]
    new_equipment = {slot: (mapper(str(v)) if v else None) for slot, v in equipment.items()}
    return new_inventory, new_equipment


def _map_character(character: dict[str, Any], mapper: ItemMap) -> bool:
    inventory, equipment = _map_kit(
        character["starting_inventory"], character["starting_equipment"], mapper
    )
    changed = (inventory, equipment) != (
        character["starting_inventory"],
        character["starting_equipment"],
    )
    character["starting_inventory"], character["starting_equipment"] = inventory, equipment
    return changed


def _map_library_kit(selection: dict[str, Any], mapper: ItemMap) -> bool:
    kit = selection.get("library_kit") or {}
    inventory, equipment = _map_kit(
        list(kit.get("inventory") or []), dict(kit.get("equipment") or {}), mapper
    )
    changed = (inventory, equipment) != (kit.get("inventory") or [], kit.get("equipment") or {})
    selection["library_kit"] = {**kit, "inventory": inventory, "equipment": equipment}
    return changed


async def map_roster_items(db: AsyncSession, adventure: Any, mapper: ItemMap) -> bool:
    """Applies ``mapper`` (id -> new id, ``None`` drops it) to every kit; True if changed."""
    characters, selection = await ensure_roster(db, adventure)
    characters, selection = deepcopy(characters), deepcopy(selection)
    changed = any([_map_character(c, mapper) for c in characters])
    changed = _map_library_kit(selection, mapper) or changed
    if changed:
        store_roster(adventure, characters, selection)
    return changed


async def remove_roster_item(db: AsyncSession, adventure: Any, item_id: str) -> bool:
    return await map_roster_items(db, adventure, lambda i: None if i == item_id else i)


async def rename_roster_item(db: AsyncSession, adventure: Any, old_id: str, new_id: str) -> bool:
    return await map_roster_items(db, adventure, lambda i: new_id if i == old_id else i)
