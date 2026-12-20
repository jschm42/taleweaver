"""Copy an adventure NPC into the current user's personal character library."""

from __future__ import annotations

import logging
from typing import Any

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.library import (
    MAX_LIBRARY_CHARACTERS,
    PortraitError,
    library_card,
    library_sheet,
    read_portrait,
    store_portrait,
)
from backend.engine.characters.sheet import ATTRIBUTES, TEXT_LIMITS
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldEntity

logger = logging.getLogger(__name__)

router = APIRouter()


class CopyNpcToLibraryPayload(BaseModel):
    template_id: str = Field(min_length=1, max_length=64)
    npc_id: str = Field(min_length=1, max_length=80)


def _teaser_from_description(description: str) -> str:
    cleaned = " ".join((description or "").split())
    limit = TEXT_LIMITS["teaser"]
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}\u2026" if cut else cleaned[:limit]


def _npc_attribute(npc: WorldEntity, stats: dict[str, Any], attr: str) -> int:
    raw_stat = stats.get(attr)
    if isinstance(raw_stat, (int, float)):
        return int(raw_stat)
    modifier = getattr(npc, f"stat_modifier_{attr}", None)
    return 10 + int(modifier or 0)


def _npc_vital(value: Any, fallback_max: Any) -> int:
    if isinstance(fallback_max, (int, float)):
        return int(fallback_max)
    if isinstance(value, (int, float)):
        return int(value)
    return 100


def sheet_from_npc(npc: WorldEntity, character_id: str) -> dict[str, Any]:
    """Build a normalized library character sheet from an adventure NPC."""
    meta = npc.metadata_json if isinstance(npc.metadata_json, dict) else {}
    stats = meta.get("stats") if isinstance(meta.get("stats"), dict) else {}
    npc_type = str(npc.npc_type or "").strip()
    role = str(meta.get("role") or "").strip() or (
        npc_type.replace("_", " ").title() if npc_type else ""
    )

    tags: list[str] = []
    if npc_type:
        tags.append(npc_type.lower())
    if meta.get("companion"):
        tags.append("companion")

    raw: dict[str, Any] = {
        "name": npc.name,
        "role": role,
        "teaser": _teaser_from_description(str(npc.description or "")),
        "description": npc.description or "",
        "goal": npc.goal or "",
        "character": npc.character or "",
        "appearance": npc.appearance or "",
        "voice": npc.voice or "",
        "tags": tags,
        "hp": _npc_vital(npc.hp, npc.max_hp),
        "stamina": _npc_vital(npc.stamina, npc.max_stamina),
        "mana": _npc_vital(npc.mana, npc.max_mana),
    }
    for attr in ATTRIBUTES:
        raw[attr] = _npc_attribute(npc, stats, attr)

    sheet = library_sheet(raw, character_id)
    if not sheet:
        raise HTTPException(status_code=400, detail="This NPC has no usable name.")
    return sheet


@router.post("/from-npc", status_code=201)
async def copy_npc_to_library(
    payload: CopyNpcToLibraryPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Copy an owned adventure's NPC (sheet and portrait) into 'My characters'."""
    count = await db.scalar(
        select(func.count())
        .select_from(UserCharacter)
        .where(UserCharacter.user_id == current_user.id)
    )
    if (count or 0) >= MAX_LIBRARY_CHARACTERS:
        raise HTTPException(
            status_code=400,
            detail=f"Your library holds at most {MAX_LIBRARY_CHARACTERS} characters.",
        )

    adventure = await db.get(AdventureTemplate, payload.template_id.strip())
    if not adventure or adventure.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Adventure not found.")

    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == adventure.id,
            WorldEntity.session_id.is_(None),
            WorldEntity.id == payload.npc_id.strip(),
            WorldEntity.entity_type == "NPC",
        )
    )
    npc = res.scalars().first()
    if not npc:
        raise HTTPException(status_code=404, detail="NPC not found.")

    character_id = str(uuid6.uuid7())
    sheet = sheet_from_npc(npc, character_id)

    try:
        image_bytes, ext = read_portrait(npc.image_url)
        if image_bytes and ext:
            sheet["profile_image"] = store_portrait(current_user.id, image_bytes, ext)
    except (OSError, PortraitError) as exc:
        logger.warning("Could not copy portrait for NPC '%s': %s", npc.id, exc)

    character = UserCharacter(
        id=character_id,
        user_id=current_user.id,
        sheet=sheet,
    )
    db.add(character)
    await db.commit()
    await db.refresh(character)
    return library_card(character)
