"""Portrait of a new own character created on the hero selection.

The player sees the portrait before keeping the character, so it is drawn as a draft first
(``characters/portrait_drafts.py``):

* ``POST /{template_id}/heroes/portrait {sheet, quality, replace}`` draws a draft from the unsaved
  sheet in the adventure's image style, with the simple (``standard``) or the advanced
  (``high``) image model; ``replace`` is the previous draft, deleted. Returns ``{profile_image}``.
* ``POST /{template_id}/heroes/portrait/keep {character_id, profile_image}`` moves the draft onto
  the library character the player just saved (``data/characters/<user_id>/``).
* ``POST /{template_id}/heroes/portrait/discard {profile_image}`` deletes a draft nobody kept.

Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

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
from backend.engine.characters.library import PortraitError, library_card
from backend.engine.characters.portrait_drafts import (
    adopt_draft,
    discard_draft,
    draft_dir,
    prune_drafts,
)
from backend.engine.characters.presets import hero_data
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

router = APIRouter(tags=["Sessions"])

URL_MAX = 500


class DraftSheet(BaseModel):
    """The parts of the unsaved sheet the portrait prompt uses."""

    name: str = Field(default="", max_length=100)
    role: str = Field(default="", max_length=200)
    appearance: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=4000)


class PortraitDraftRequest(BaseModel):
    sheet: DraftSheet
    quality: Literal["standard", "high"] = "standard"
    replace: Optional[str] = Field(default=None, max_length=URL_MAX)


class PortraitKeepRequest(BaseModel):
    character_id: str = Field(min_length=1, max_length=64)
    profile_image: str = Field(min_length=1, max_length=URL_MAX)


class PortraitDiscardRequest(BaseModel):
    profile_image: str = Field(min_length=1, max_length=URL_MAX)


async def _own_heroes_adventure(
    db: AsyncSession, template_id: str, user: User
) -> AdventureTemplate:
    adventure = await playable_adventure(db, template_id, user)
    if not hero_data(adventure)[1]["allow_library"]:
        raise HTTPException(status_code=403, detail="This adventure offers no own characters.")
    return adventure


@router.post("/{template_id}/heroes/portrait")
async def draw_portrait_draft(
    template_id: str,
    payload: PortraitDraftRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    adventure = await _own_heroes_adventure(db, template_id, current_user)
    if not can_redraw_portrait(current_user):
        raise HTTPException(status_code=400, detail="Image generation is not set up.")
    prune_drafts(current_user.id)
    try:
        url = await draw_portrait(
            payload.sheet.model_dump(),
            current_user,
            entity_id=f"draft_{current_user.id}",
            target_dir=draft_dir(current_user.id),
            style_instruction=_style_instruction(current_user, adventure, apply_style=True),
            use_advanced_model=payload.quality == "high",
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Drawing the portrait timed out.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not url:
        raise HTTPException(status_code=502, detail="The image provider returned no portrait.")
    discard_draft(current_user.id, payload.replace)
    return {"profile_image": url}


@router.post("/{template_id}/heroes/portrait/keep")
async def keep_portrait_draft(
    template_id: str,
    payload: PortraitKeepRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _own_heroes_adventure(db, template_id, current_user)
    character = await owned_character(db, payload.character_id, current_user)
    try:
        url = adopt_draft(current_user.id, payload.profile_image)
    except PortraitError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    replace_portrait(character, current_user, url)
    await db.commit()
    await db.refresh(character)
    return library_card(character)


@router.post("/{template_id}/heroes/portrait/discard", status_code=204)
async def discard_portrait_draft(
    template_id: str,
    payload: PortraitDiscardRequest,
    current_user: User = Depends(get_current_user),
) -> None:
    # Only the user's own drafts folder is touched, so no adventure lookup is needed.
    discard_draft(current_user.id, payload.profile_image)
