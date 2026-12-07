"""Portraits of library characters: draw one in a chosen image style, or upload one.

The style is a catalog id (resolved like an adventure's style) or a free description; the
last one used is kept on the character. Files go to ``data/characters/<user_id>/`` only.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.user_character_access import owned_character
from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.style_catalog import resolve_style_instruction
from backend.engine.characters.library import (
    MAX_PORTRAIT_BYTES,
    PortraitError,
    checked_portrait,
    library_card,
    portrait_dir,
    portrait_prompt,
    remove_portrait,
    store_portrait,
)
from backend.engine.media.media_engine import MediaEngine
from backend.models.user import User
from backend.models.user_character import UserCharacter

logger = logging.getLogger(__name__)

router = APIRouter()


class PortraitRequest(BaseModel):
    image_style: Optional[str] = Field(default=None, max_length=200)
    prompt: Optional[str] = Field(default=None, max_length=1500)
    use_advanced_model: bool = False


def replace_portrait(character: UserCharacter, user: User, url: str) -> None:
    """Puts ``url`` on the character and deletes its previous portrait file."""
    sheet = dict(character.sheet or {})
    remove_portrait(user.id, sheet.get("profile_image"))
    sheet["profile_image"] = url
    character.sheet = sheet


async def draw_portrait(
    sheet: dict[str, Any],
    user: User,
    *,
    entity_id: str,
    target_dir: str,
    style_instruction: Optional[str],
    prompt: Optional[str] = None,
    use_advanced_model: bool = False,
) -> Optional[str]:
    """Draws a portrait of the sheet's character into ``target_dir``; returns its URL."""
    return await asyncio.wait_for(
        MediaEngine.generate_entity_image(
            prompt=portrait_prompt(sheet, prompt),
            adventure_id=entity_id,
            entity_id=entity_id,
            entity_type="PROTAGONIST",
            user_config={"t2i_settings": user.t2i_settings},
            api_keys=user.encrypted_api_keys,
            style_instruction=style_instruction,
            use_advanced_model=use_advanced_model,
            target_dir=target_dir,
        ),
        timeout=float(settings.VISUAL_TIMEOUT),
    )


@router.post("/{character_id}/portrait/generate")
async def generate_portrait(
    character_id: str,
    payload: PortraitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    character = await owned_character(db, character_id, current_user)
    style = (payload.image_style or "").strip()
    style_instruction = (
        resolve_style_instruction([style], current_user.image_styles_catalog) if style else None
    )
    try:
        url = await draw_portrait(
            character.sheet or {},
            current_user,
            entity_id=character.id,
            target_dir=portrait_dir(current_user.id),
            style_instruction=style_instruction,
            prompt=payload.prompt,
            use_advanced_model=payload.use_advanced_model,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Drawing the portrait timed out.") from exc
    except ValueError as exc:
        # Missing image model or key: the message says what to configure.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not url:
        raise HTTPException(status_code=502, detail="The image provider returned no portrait.")
    replace_portrait(character, current_user, url)
    character.image_style = (payload.image_style or "").strip() or None
    await db.commit()
    await db.refresh(character)
    return library_card(character)


@router.post("/{character_id}/portrait/upload")
async def upload_portrait(
    character_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    character = await owned_character(db, character_id, current_user)
    try:
        data, ext = checked_portrait(await file.read(MAX_PORTRAIT_BYTES + 1))
        url = store_portrait(current_user.id, data, ext)
    except PortraitError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    replace_portrait(character, current_user, url)
    await db.commit()
    await db.refresh(character)
    return library_card(character)
