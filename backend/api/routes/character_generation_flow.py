"""Runs the AI character tasks for the library and the editor's hero presets.

Prompts and schema: ``engine/characters/sheet_generator.py``. Both tasks use the small model
and store nothing; the caller returns the result to the form's draft.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from backend.api.routes.adventures.templates import _small_model_choice
from backend.core.llm_router import GameMasterLLM
from backend.engine.characters.sheet_generator import (
    MAX_PROMPT_LENGTH,
    CharacterDraftSchema,
    build_character_prompt,
    build_idea_prompt,
    character_system_prompt,
    clean_idea,
    draft_to_sheet,
    idea_system_prompt,
)
from backend.models.user import User

logger = logging.getLogger(__name__)


class CharacterGenerateRequest(BaseModel):
    prompt: str = Field("", max_length=MAX_PROMPT_LENGTH)
    name: str = Field("", max_length=100)


class CharacterIdeaRequest(BaseModel):
    prompt: str = Field("", max_length=MAX_PROMPT_LENGTH)
    name: str = Field("", max_length=100)


class CharacterIdeaResponse(BaseModel):
    text: str


class GenerationContext(BaseModel):
    """What an adventure adds: its language, known tags and (optionally) its setting."""

    language: Optional[str] = None
    setting: str = ""
    known_tags: list[str] = []


def _llm(user: User) -> tuple[GameMasterLLM, str]:
    provider, model = _small_model_choice(user)
    try:
        return GameMasterLLM(user=user, provider=provider, model_category="small"), model
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="No language model is set up for AI generation."
        ) from exc


async def generate_sheet(
    user: User, request: CharacterGenerateRequest, context: GenerationContext
) -> dict[str, Any]:
    llm, model = _llm(user)
    try:
        draft = await llm.aexecute_complex_task(
            character_system_prompt(context.language),
            build_character_prompt(
                request.prompt, request.name, context.setting, context.known_tags
            ),
            CharacterDraftSchema,
            model,
            operation="character.generate",
        )
    except Exception as exc:
        logger.error("Character generation failed for user %s: %s", user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the character.") from exc
    return draft_to_sheet(draft)


async def suggest_idea(
    user: User, request: CharacterIdeaRequest, context: GenerationContext
) -> CharacterIdeaResponse:
    llm, model = _llm(user)
    try:
        text = await llm.aexecute_simple_task(
            system_prompt=idea_system_prompt(context.language),
            user_prompt=build_idea_prompt(
                request.prompt, context.setting, context.known_tags, request.name
            ),
            model=model,
        )
    except Exception as exc:
        logger.error("Character idea failed for user %s: %s", user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to write a character idea.") from exc
    return CharacterIdeaResponse(text=clean_idea(text))
