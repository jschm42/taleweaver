"""Distributes a stack item over its places when a session starts or takes in a region."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.interaction.item_stack_world import MAX_ID_LENGTH, StackWorld, pile_entry
from backend.engine.interaction.script_item_apply import clone_row
from backend.engine.rules.item_stack_places import remove_stack_places
from backend.engine.rules.item_stacks import (
    QUANTITY_KEY,
    STACK_LEDGER_KEY,
    item_stack_of,
)
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.models.world_entity import WorldEntity

logger = logging.getLogger(__name__)


def _place_id(base_id: str, at: str, taken: set[str]) -> str:
    stem = f"{base_id}__{at}"[: MAX_ID_LENGTH - 4].upper()
    candidate, number = stem, 1
    while candidate in taken:
        number += 1
        candidate = f"{stem}_{number}"
    taken.add(candidate)
    return candidate


async def place_item_stacks(
    db: Any,
    state: Any,
    sources: Iterable[WorldEntity],
    scene_ids: set[str],
    only_at: set[str] | None = None,
) -> None:
    """Creates the piles of every stack item's further places.

    ``sources``: the template rows with the stack blocks. ``only_at`` (upper-case IDs) limits it
    to scenes and holders that are new in a session that takes in a region.
    """
    places = [
        (str(entity.id).upper(), place)
        for entity in sources
        for place in (item_stack_of(entity) or {}).get("places", [])
        if only_at is None or place["at"].upper() in only_at
    ]
    if not places:
        return
    res = await db.execute(select(WorldEntity).where(WorldEntity.session_id == state.session_id))
    rows = {str(e.id).upper(): e for e in res.scalars().all() if e.id}
    scenes = {scene_id.upper(): scene_id for scene_id in scene_ids}
    states = dict(state.entity_states or {})
    taken = set(rows)
    for base_id, place in places:
        base, at = rows.get(base_id), place["at"].upper()
        holder = rows.get(at)
        if base is None or not (at in scenes or _can_hold(holder)):
            logger.warning("[Stacks] %s: no scene, container or NPC '%s'.", base_id, at)
            continue
        pile = _new_pile(base, _place_id(base.id, at, taken), place, scenes.get(at), holder)
        db.add(pile)
        states[pile.id] = {
            "current_scene_id": pile.current_scene_id,
            "is_hidden": pile.is_hidden,
            "cloned_from": base.id,
            QUANTITY_KEY: place[QUANTITY_KEY],
        }
        if at not in scenes:
            _put_into(states, holder, pile)
    state.entity_states = states
    flag_modified(state, "entity_states")
    await db.flush()


def _can_hold(holder: WorldEntity | None) -> bool:
    if holder is None:
        return False
    return holder.entity_type == "NPC" or holder.item_type in {"CONTAINER", "CONTAINER_SWITCH"}


def _new_pile(
    base: WorldEntity,
    pile_id: str,
    place: dict[str, Any],
    scene_id: str | None,
    holder: WorldEntity | None,
) -> WorldEntity:
    """A pile in a scene, in a container (lies in its scene) or with an NPC (out of sight)."""
    hidden = bool(place["hidden"])
    if scene_id is None and holder is not None:
        with_npc = holder.entity_type == "NPC"
        scene_id = INVENTORY_SCENE_ID if with_npc else str(holder.current_scene_id or "")
        hidden = with_npc
    return clone_row(base, {"new_id": pile_id, "current_scene_id": scene_id, "is_hidden": hidden})


def _put_into(states: dict[str, Any], holder: Any, pile: WorldEntity) -> None:
    entry = states.get(holder.id)
    listed = entry.get("inventory") if isinstance(entry, dict) else None
    contents = [*(listed if isinstance(listed, list) else holder.inventory or [])]
    contents.append(pile_entry(pile))
    holder.inventory = contents
    if isinstance(entry, dict) and isinstance(listed, list):
        states[holder.id] = {**entry, "inventory": contents}


async def forget_stack_places(db: Any, template_id: str, holder_ids: set[str]) -> None:
    """Nothing of a template's stacks lies any more at deleted scenes, containers and NPCs."""
    gone = {holder_id.upper() for holder_id in holder_ids}
    rows = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id, WorldEntity.session_id.is_(None)
        )
    )
    for item in rows.scalars().all():
        remove_stack_places(item, gone)


async def start_stack_ledger(db: Any, state: Any, avatar: Any) -> None:
    """The quantities the protagonist starts with are no change: no trigger fires for them."""
    world = StackWorld(db, state, avatar)
    if not await world.load():
        return
    world.states[STACK_LEDGER_KEY] = world.carried_quantities()
    world.changed = True
    world.save()
