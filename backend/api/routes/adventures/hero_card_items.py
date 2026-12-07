"""Starting items on the hero selection cards (``GET /{template_id}/heroes``).

A prepared character starts with its own items, a library character with the adventure's
library kit, the Ghost with nothing. The item ids are resolved against the adventure's template
objects so the detail view can show name, picture and description.
Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.hero_details import item_views, kit_entries
from backend.engine.characters.presets import find_preset
from backend.models.world_entity import WorldEntity

Kit = list[tuple[str, Optional[str]]]


def _kit_of(card: dict[str, Any], characters: list[dict], selection: dict[str, Any]) -> Kit:
    source = card.get("source") or "adventure"
    if source == "library":
        kit = selection.get("library_kit") or {}
        return kit_entries(kit.get("inventory") or [], kit.get("equipment") or {})
    character = find_preset(characters, card["id"]) if source == "adventure" else None
    if not character:
        return []
    return kit_entries(
        character.get("starting_inventory") or [], character.get("starting_equipment") or {}
    )


async def _template_objects(db: AsyncSession, template_id: str, ids: set[str]) -> dict[str, Any]:
    if not ids:
        return {}
    result = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
            WorldEntity.entity_type == "OBJECT",
            WorldEntity.id.in_(ids),
        )
    )
    return {str(entity.id): entity for entity in result.scalars().all()}


async def attach_hero_items(
    db: AsyncSession,
    template_id: str,
    choices: dict[str, Any],
    characters: list[dict],
    selection: dict[str, Any],
) -> dict[str, Any]:
    """Adds ``items`` to every hero card of ``choices`` and returns it."""
    kits = {card["id"]: _kit_of(card, characters, selection) for card in choices["heroes"]}
    wanted = {item_id for kit in kits.values() for item_id, _slot in kit}
    objects = await _template_objects(db, template_id, wanted)
    for card in choices["heroes"]:
        card["items"] = item_views(kits[card["id"]], objects)
    return choices
