"""The items an NPC (e.g. the companion) carries, as item dicts."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.rules.item_payload import entity_to_item_dict
from backend.engine.scripting.item_transfer import ref_id
from backend.models.world_entity import WorldEntity


def held_entries(entity_states: dict[str, Any], row: WorldEntity) -> list[Any]:
    """What an NPC carries: its session inventory override, else the row's inventory."""
    entry = entity_states.get(row.id) if isinstance(entity_states.get(row.id), dict) else {}
    held = entry.get("inventory")
    return list(held) if isinstance(held, list) else list(row.inventory or [])


async def held_items(
    db: AsyncSession, session_id: str, entries: list[Any], image_map: dict[str, Any]
) -> list[dict[str, Any]]:
    """Item dicts for the entries an NPC carries; the item rows supply name, type, image."""
    ids = [ref_id(entry) for entry in entries if ref_id(entry)]
    if not ids:
        return []
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == session_id, func.upper(WorldEntity.id).in_(ids)
        )
    )
    rows = {str(row.id).upper(): row for row in res.scalars().all()}
    items: list[dict[str, Any]] = []
    for entry in entries:
        row = rows.get(ref_id(entry))
        item = entity_to_item_dict(row) if row is not None else dict(entry or {})
        if not isinstance(entry, dict) and row is None:
            item = {"id": str(entry), "name": str(entry)}
        item["image_url"] = image_map.get(item.get("id")) or item.get("image_url")
        items.append(item)
    return items
