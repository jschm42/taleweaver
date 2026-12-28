"""Copy an NPC of an own adventure into "My characters" (section 6.3 of the hero spec)."""

from __future__ import annotations

import logging
from typing import Any

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.user_character_access import ensure_room
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.from_npc import copy_warnings, sheet_from_npc
from backend.engine.characters.library import (
    PortraitError,
    library_card,
    read_portrait,
    store_portrait,
)
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldEntity

logger = logging.getLogger(__name__)
router = APIRouter()


class NpcReference(BaseModel):
    template_id: str = Field(min_length=1, max_length=64)
    npc_id: str = Field(min_length=1, max_length=50)


async def _template_npc(db: AsyncSession, template_id: str, npc_id: str) -> WorldEntity:
    result = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
            WorldEntity.id == npc_id,
            WorldEntity.entity_type == "NPC",
        )
    )
    npc = result.scalars().first()
    if npc is None:
        raise HTTPException(status_code=404, detail="NPC not found.")
    return npc


def _copy_portrait(user_id: str, npc: WorldEntity, sheet: dict[str, Any]) -> list[str]:
    """Stores the NPC's image as the character's own portrait; returns warnings."""
    if not npc.image_url:
        return []
    try:
        image, ext = read_portrait(npc.image_url)
        if image and ext:
            sheet["profile_image"] = store_portrait(user_id, image, ext)
            return []
    except (OSError, PortraitError):
        logger.warning("Could not copy the portrait of an NPC.", exc_info=True)
    return ["The portrait could not be copied."]


@router.post("/from-npc", status_code=201)
async def copy_npc_to_library(
    payload: NpcReference,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    adventure = await _get_owned_adventure_or_404(db, payload.template_id, current_user.id)
    npc = await _template_npc(db, adventure.id, payload.npc_id)
    await ensure_room(db, current_user)
    character_id = str(uuid6.uuid7())
    sheet = sheet_from_npc(npc, character_id)
    if sheet is None:
        raise HTTPException(status_code=400, detail="A character needs a name.")
    warnings = copy_warnings(npc) + _copy_portrait(current_user.id, npc, sheet)
    character = UserCharacter(id=character_id, user_id=current_user.id, sheet=sheet)
    db.add(character)
    await db.commit()
    await db.refresh(character)
    return {**library_card(character), "warnings": warnings}
