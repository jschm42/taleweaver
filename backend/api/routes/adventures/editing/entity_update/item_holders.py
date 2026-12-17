"""Keeps a template item in one holder when the editor assigns it to somebody else.

Only items *newly* added to a holder move; references that were already stored twice stay as
they are. The adventure's characters (and the library kit) may share an item among themselves,
because only one of them is played: they count as one holder here.
"""

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.entity_update.fields import (
    ref_id,
    ref_ids,
    template_rows,
)
from backend.engine.characters.roster_items import map_roster_items
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity

INVENTORY_LOCATION = "INVENTORY"


async def detach_from_entities(
    db: AsyncSession, template_id: str, item_ids: set[str], keeper_id: Optional[str] = None
) -> None:
    """Remove the items from every NPC and container except ``keeper_id``."""
    if not item_ids:
        return
    for holder in await template_rows(db, WorldEntity, template_id):
        if holder.id == keeper_id or not ref_ids(holder.inventory) & item_ids:
            continue
        holder.inventory = [entry for entry in holder.inventory if ref_id(entry) not in item_ids]


def _place_with(holder: WorldEntity, item: WorldEntity) -> None:
    """NPCs carry items out of sight; a container's contents lie in the container's scene."""
    carried = holder.entity_type == "NPC"
    item.is_in_inventory = carried
    item.current_scene_id = INVENTORY_LOCATION if carried else holder.current_scene_id


async def take_new_items(
    db: AsyncSession,
    adventure: AdventureTemplate,
    holder: WorldEntity,
    previous_inventory: Optional[list[Any]],
) -> None:
    """Move the items the NPC or container did not hold before from their previous holders."""
    new_ids = ref_ids(holder.inventory) - ref_ids(previous_inventory) - {holder.id}
    if not new_ids:
        return
    await detach_from_entities(db, adventure.id, new_ids, keeper_id=holder.id)
    await map_roster_items(db, adventure, lambda item_id: None if item_id in new_ids else item_id)
    for item in await template_rows(
        db,
        WorldEntity,
        adventure.id,
        WorldEntity.id.in_(new_ids),
        WorldEntity.entity_type == "OBJECT",
    ):
        _place_with(holder, item)
