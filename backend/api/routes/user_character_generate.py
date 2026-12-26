"""AI help for a library character (no adventure, so no setting and no starting items): the
profile, stats and combat skills (special attacks and talents) from a description, a single
field of the form, and a description idea. Nothing is stored; the "My characters" editor puts the result into its
draft."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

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
from backend.models.user import User

router = APIRouter()


@router.post("/generate/sheet")
async def generate_character_sheet(
    payload: CharacterGenerateRequest, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await generate_sheet(current_user, payload, GenerationContext(allow_combat=True))


@router.post("/generate/field")
async def generate_character_field(
    payload: CharacterFieldRequest, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await generate_field(current_user, payload, GenerationContext())


@router.post("/generate/idea", response_model=CharacterIdeaResponse)
async def suggest_character_idea(
    payload: CharacterIdeaRequest, current_user: User = Depends(get_current_user)
) -> CharacterIdeaResponse:
    return await suggest_idea(current_user, payload, GenerationContext())
