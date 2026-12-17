"""Keeps the template items the adventure's characters start with in the ``INVENTORY`` location.

Every item a character (or the library kit) starts with is held in ``INVENTORY``, so it is not
lying around in a scene; an item no character carries any more (and no NPC holds) goes back to
the start scene. An item a character starts with from now on leaves the NPC or container that
held it. Called after every editor write to the characters' starting items.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.entity_update.fields import ref_ids, template_rows
from backend.api.routes.adventures.editing.entity_update.item_holders import (
    INVENTORY_LOCATION,
    detach_from_entities,
)
from backend.engine.characters.hero_kit import roster_item_ids
from backend.engine.characters.presets import hero_data
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.models.world_entity import WorldEntity


def carried_item_ids(adventure: Any) -> set[str]:
    """Every item id a character or the library kit starts with."""
    return roster_item_ids(*hero_data(adventure))


def _npc_held_ids(npcs: list[WorldEntity]) -> set[str]:
    held: set[str] = set()
    for npc in npcs:
        held |= ref_ids(npc.inventory)
    return held


async def sync_roster_items(db: AsyncSession, adventure: Any, previous_ids: set[str]) -> None:
    """Mark carried items as in inventory; put dropped ones (not held by an NPC) back in play.

    ``previous_ids`` are the ``carried_item_ids`` before the write.
    """
    template_id = adventure.id
    carried_ids = carried_item_ids(adventure)
    await detach_from_entities(db, template_id, carried_ids - previous_ids)
    objects = await template_rows(db, WorldEntity, template_id, WorldEntity.entity_type == "OBJECT")
    npc_held = _npc_held_ids(
        await template_rows(db, WorldEntity, template_id, WorldEntity.entity_type == "NPC")
    )
    start_scene: Optional[str] = None
    for obj in objects:
        if obj.id in carried_ids:
            obj.is_in_inventory = True
            obj.current_scene_id = INVENTORY_LOCATION
            continue
        if not obj.is_in_inventory or obj.id in npc_held:
            continue
        obj.is_in_inventory = False
        if obj.current_scene_id == INVENTORY_LOCATION:
            start_scene = start_scene or await AdventureLogic.resolve_initial_scene_id(
                db, template_id
            )
            obj.current_scene_id = start_scene or obj.current_scene_id
