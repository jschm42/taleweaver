"""Portrait of a new own character created on the hero selection.

``POST /{template_id}/heroes/portrait {character_id, quality}`` draws the portrait of a library
character the player just created for this adventure, in the adventure's image style, with the
simple (``standard``) or the advanced (``high``) image model. The portrait is stored on the
library character (``data/characters/<user_id>/``), so the session started with it next shows
it and the player keeps it. Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.hero_routes import playable_adventure
from backend.api.routes.adventures.library_hero_flow import can_redraw_portrait
from backend.api.routes.adventures.script_image import _style_instruction
from backend.api.routes.user_character_access import owned_character
from backend.api.routes.user_character_portrait import draw_portrait, replace_portrait
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.library import library_card
from backend.engine.characters.presets import hero_data
from backend.models.user import User

router = APIRouter(tags=["Sessions"])


class NewHeroPortraitRequest(BaseModel):
    character_id: str = Field(min_length=1, max_length=64)
    quality: Literal["standard", "high"] = "standard"


@router.post("/{template_id}/heroes/portrait")
async def draw_new_hero_portrait(
    template_id: str,
    payload: NewHeroPortraitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    adventure = await playable_adventure(db, template_id, current_user)
    if not hero_data(adventure)[1]["allow_library"]:
        raise HTTPException(status_code=403, detail="This adventure offers no own characters.")
    if not can_redraw_portrait(current_user):
        raise HTTPException(status_code=400, detail="Image generation is not set up.")
    character = await owned_character(db, payload.character_id, current_user)
    try:
        url = await draw_portrait(
            character,
            current_user,
            style_instruction=_style_instruction(current_user, adventure, apply_style=True),
            use_advanced_model=payload.quality == "high",
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Drawing the portrait timed out.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not url:
        raise HTTPException(status_code=502, detail="The image provider returned no portrait.")
    replace_portrait(character, current_user, url)
    await db.commit()
    await db.refresh(character)
    return library_card(character)
