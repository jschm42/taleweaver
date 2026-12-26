"""AI help for the editor's characters: sheet parts from a description, one field, an idea.

``parts`` picks what to generate: profile, stats, starting items (from the adventure's
carriable items) and combat skills. ``use_setting`` lets the adventure's title, tone, teaser,
plot and rules shape the character; the adventure's language and known tags apply in any case.
Nothing is stored: the character page puts the result into its draft. Prompts:
``engine/characters/sheet_generator.py`` and ``sheet_parts.py``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.character_generation_flow import (
    CharacterFieldRequest,
    CharacterGenerateRequest,
    CharacterIdeaRequest,
    CharacterIdeaResponse,
    GenerationContext,
    generate_field,
    generate_sheet,
    suggest_idea,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.characters.presets import hero_data
from backend.engine.characters.sheet_generator import adventure_setting
from backend.engine.characters.sheet_parts import carriable_items
from backend.models.user import User
from backend.models.world_entity import WorldEntity

router = APIRouter(tags=["Editor"])


class HeroGenerateRequest(CharacterGenerateRequest):
    use_setting: bool = True


class HeroFieldRequest(CharacterFieldRequest):
    use_setting: bool = True


class HeroIdeaRequest(CharacterIdeaRequest):
    use_setting: bool = True


async def _item_catalog(db: AsyncSession, template_id: str) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(WorldEntity)
        .where(WorldEntity.template_id == template_id, WorldEntity.entity_type == "OBJECT")
        .order_by(WorldEntity.id)
    )
    return carriable_items(rows.scalars().all())


async def _context(
    db: AsyncSession, template_id: str, user: User, use_setting: bool, with_parts: bool = False
) -> GenerationContext:
    adventure = await _get_owned_adventure_or_404(db, template_id, user.id)
    _, selection = hero_data(adventure)
    rules = adventure.rule_enforcement_mode != "chat"
    return GenerationContext(
        language=adventure.language or "English",
        setting=adventure_setting(adventure) if use_setting else "",
        known_tags=selection["known_tags"],
        item_catalog=await _item_catalog(db, template_id) if with_parts and rules else None,
        allow_combat=with_parts and rules,
    )


@router.post("/{template_id}/editor/heroes/generate")
async def generate_hero_sheet(
    template_id: str,
    payload: HeroGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    context = await _context(db, template_id, current_user, payload.use_setting, with_parts=True)
    return await generate_sheet(current_user, payload, context)


@router.post("/{template_id}/editor/heroes/generate-field")
async def generate_hero_field(
    template_id: str,
    payload: HeroFieldRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    context = await _context(db, template_id, current_user, payload.use_setting)
    return await generate_field(current_user, payload, context)


@router.post("/{template_id}/editor/heroes/idea", response_model=CharacterIdeaResponse)
async def suggest_hero_idea(
    template_id: str,
    payload: HeroIdeaRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CharacterIdeaResponse:
    context = await _context(db, template_id, current_user, payload.use_setting)
    return await suggest_idea(current_user, payload, context)
