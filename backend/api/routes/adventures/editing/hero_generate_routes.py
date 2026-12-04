"""AI help for the editor's hero presets: a sheet from a description and a description idea.

``use_setting`` lets the adventure's title, tone, teaser, plot and rules shape the character;
the adventure's language and known tags apply in any case. Nothing is stored: the Selectable
heroes panel puts the result into its draft. Prompts: ``engine/characters/sheet_generator.py``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.character_generation_flow import (
    CharacterGenerateRequest,
    CharacterIdeaRequest,
    CharacterIdeaResponse,
    GenerationContext,
    generate_sheet,
    suggest_idea,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.presets import hero_data
from backend.engine.characters.sheet_generator import adventure_setting
from backend.models.user import User

router = APIRouter(tags=["Editor"])


class HeroGenerateRequest(CharacterGenerateRequest):
    use_setting: bool = True


class HeroIdeaRequest(CharacterIdeaRequest):
    use_setting: bool = True


async def _context(
    db: AsyncSession, template_id: str, user: User, use_setting: bool
) -> GenerationContext:
    adventure = await _get_owned_adventure_or_404(db, template_id, user.id)
    _, selection, _ = hero_data(adventure)
    return GenerationContext(
        language=adventure.language or "English",
        setting=adventure_setting(adventure) if use_setting else "",
        known_tags=selection["known_tags"],
    )


@router.post("/{template_id}/editor/heroes/generate")
async def generate_hero_sheet(
    template_id: str,
    payload: HeroGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    context = await _context(db, template_id, current_user, payload.use_setting)
    return await generate_sheet(current_user, payload, context)


@router.post("/{template_id}/editor/heroes/idea", response_model=CharacterIdeaResponse)
async def suggest_hero_idea(
    template_id: str,
    payload: HeroIdeaRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CharacterIdeaResponse:
    context = await _context(db, template_id, current_user, payload.use_setting)
    return await suggest_idea(current_user, payload, context)
