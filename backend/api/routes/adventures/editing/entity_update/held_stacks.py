"""Item stacks as the editor sets them on the scene, container or NPC that holds them."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.entity_update.fields import ref_ids, template_rows
from backend.api.routes.adventures.editing.schemas import HeldStack
from backend.engine.rules.item_stacks import (
    ITEM_STACK_KEY,
    MAX_STACK_PLACES,
    item_stack_of,
    normalize_item_stack,
)
from backend.models.world_entity import WorldEntity


def _starts_here(item: WorldEntity, holder: Any, entities: list[WorldEntity]) -> bool:
    """Whether the item itself (not only some more of it) lies at the holder."""
    if isinstance(holder, WorldEntity):
        return item.id in ref_ids(holder.inventory)
    if item.current_scene_id != holder.id:
        return False
    return not any(item.id in ref_ids(entity.inventory) for entity in entities)


def _stack_with(
    item: WorldEntity, holder: Any, held: HeldStack | None, starts_here: bool
) -> dict[str, Any]:
    stack = item_stack_of(item) or {}
    holder_key = str(holder.id).upper()
    places = [place for place in stack["places"] if place["at"].upper() != holder_key]
    if held is None:
        return {**stack, "places": places}
    if starts_here:
        return {**stack, "quantity": held.quantity, "places": places}
    if len(places) >= MAX_STACK_PLACES:
        raise HTTPException(
            status_code=400, detail=f"{item.id} already lies in {MAX_STACK_PLACES} places."
        )
    hidden = held.hidden and not isinstance(holder, WorldEntity)
    places.append({"at": holder.id, "quantity": held.quantity, "hidden": hidden})
    return {**stack, "places": places}


async def update_held_stacks(
    db: AsyncSession, template_id: str, holder: Any, held_stacks: list[HeldStack]
) -> None:
    """Sets the complete list of stacks at a scene, container or NPC.

    For an item that starts there this is its own ``quantity``. Leaving such an item out does not
    take it away: where an item starts is changed by moving the item.
    """
    entities = await template_rows(db, WorldEntity, template_id)
    stacked = {str(e.id).upper(): e for e in entities if item_stack_of(e) is not None}
    wanted = {held.item_id.strip().upper(): held for held in held_stacks}
    unknown = sorted(wanted.keys() - stacked.keys())
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"Not an item with a quantity: {', '.join(unknown)}."
        )
    for item_id, item in stacked.items():
        starts_here = _starts_here(item, holder, entities)
        changed = normalize_item_stack(_stack_with(item, holder, wanted.get(item_id), starts_here))
        if changed != item_stack_of(item):
            item.metadata_json = {**(item.metadata_json or {}), ITEM_STACK_KEY: changed}
