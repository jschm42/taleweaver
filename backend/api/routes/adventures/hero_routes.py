"""Heroes a player can start an adventure with.

``GET /{template_id}/heroes``: selection mode, preselected hero and one card per hero (the
default hero, the adventure's presets and, with ``allow_library``, the player's own library
characters). The session start takes the chosen id as ``hero_id``. Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.library_hero_flow import can_redraw_portrait, library_cards
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.hero_choice import hero_choices
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.user import User

router = APIRouter(tags=["Sessions"])


@router.get("/{template_id}/heroes")
async def list_heroes(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adventure = await db.get(AdventureTemplate, template_id)
    # Same access rule as the session start: the owner, or anyone once the adventure is ready.
    if not adventure or (adventure.owner_id != current_user.id and not adventure.is_ready):
        raise HTTPException(status_code=404, detail="Adventure not found.")
    result = await db.execute(
        select(Avatar)
        .where(Avatar.template_id == template_id)
        .order_by(Avatar.created_at.asc(), Avatar.id.asc())
        .limit(1)
    )
    return hero_choices(
        adventure,
        result.scalars().first(),
        await library_cards(db, adventure, current_user),
        can_redraw_portrait(current_user),
    )
