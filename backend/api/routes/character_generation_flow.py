"""Runs the AI character tasks for the library and the editor's characters.

Prompts and schemas: ``engine/characters/sheet_generator.py`` (profile and stats) and
``sheet_parts.py`` (starting items, editor only; combat skills). All tasks use the small
model and store nothing; the caller returns the result to the form's draft.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from backend.api.routes.adventures.templates import _small_model_choice
from backend.core.llm_router import GameMasterLLM
from backend.engine.characters.field_generator import (
    CharacterField,
    build_field_prompt,
    field_system_prompt,
    field_value,
)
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
from backend.engine.characters.sheet_parts import (
    DEFAULT_PARTS,
    ITEMS_SYSTEM_PROMPT,
    CharacterCombatDraft,
    CharacterItemsDraft,
    build_combat_prompt,
    build_items_prompt,
    character_summary,
    combat_system_prompt,
    combat_to_sheet,
    items_to_sheet,
    pick_parts,
    wanted_parts,
)
from backend.models.user import User

logger = logging.getLogger(__name__)


class CharacterGenerateRequest(BaseModel):
    prompt: str = Field("", max_length=MAX_PROMPT_LENGTH)
    name: str = Field("", max_length=100)
    # What to generate: profile, stats, items (in an adventure only), combat.
    parts: list[str] = Field(default_factory=lambda: list(DEFAULT_PARTS), max_length=4)
    # The form's current sheet: the items and combat parts build on it.
    sheet: dict[str, Any] = Field(default_factory=dict)


class CharacterIdeaRequest(BaseModel):
    prompt: str = Field("", max_length=MAX_PROMPT_LENGTH)
    name: str = Field("", max_length=100)


class CharacterFieldRequest(BaseModel):
    field: CharacterField
    # The author's description of the character, if they wrote one.
    prompt: str = Field("", max_length=MAX_PROMPT_LENGTH)
    # The form's current sheet: the field has to fit it.
    sheet: dict[str, Any] = Field(default_factory=dict)


class CharacterIdeaResponse(BaseModel):
    text: str


class GenerationContext(BaseModel):
    """What an adventure adds: its language, known tags and (optionally) its setting."""

    language: Optional[str] = None
    setting: str = ""
    known_tags: list[str] = []
    # The adventure's carriable items (``sheet_parts.carriable_items``); None: no items part.
    item_catalog: Optional[list[dict[str, Any]]] = None
    allow_combat: bool = False

    def parts(self, requested: list[str]) -> list[str]:
        allowed = ["profile", "stats"]
        allowed += ["items"] if self.item_catalog is not None else []
        allowed += ["combat"] if self.allow_combat else []
        return list(wanted_parts(requested, allowed))


def _llm(user: User) -> tuple[GameMasterLLM, str]:
    provider, model = _small_model_choice(user)
    try:
        return GameMasterLLM(user=user, provider=provider, model_category="small"), model
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="No language model is set up for AI generation."
        ) from exc


def _sheet_description(request: CharacterGenerateRequest, parts: list[str]) -> str:
    """Stats alone are balanced for the character the form already holds."""
    if "profile" in parts or not request.sheet:
        return request.prompt
    current = f"THE CHARACTER (keep who they are):\n{character_summary(request.sheet)}"
    return f"{current}\n\n{request.prompt}".strip()


async def _profile_and_stats(
    llm: GameMasterLLM,
    model: str,
    request: CharacterGenerateRequest,
    context: GenerationContext,
    parts: list[str],
) -> dict[str, Any]:
    description = _sheet_description(request, parts)
    draft = await llm.aexecute_complex_task(
        character_system_prompt(context.language),
        build_character_prompt(description, request.name, context.setting, context.known_tags),
        CharacterDraftSchema,
        model,
        operation="character.generate",
    )
    return draft_to_sheet(draft)


async def _items(
    llm: GameMasterLLM, model: str, sheet: dict[str, Any], prompt: str, context: GenerationContext
) -> dict[str, Any]:
    catalog = context.item_catalog or []
    draft = await llm.aexecute_complex_task(
        ITEMS_SYSTEM_PROMPT,
        build_items_prompt(sheet, catalog, prompt),
        CharacterItemsDraft,
        model,
        operation="character.generate_items",
    )
    return items_to_sheet(draft, catalog)


async def _combat(
    llm: GameMasterLLM, model: str, sheet: dict[str, Any], prompt: str, context: GenerationContext
) -> dict[str, Any]:
    draft = await llm.aexecute_complex_task(
        combat_system_prompt(context.language),
        build_combat_prompt(sheet, context.setting, prompt),
        CharacterCombatDraft,
        model,
        operation="character.generate_combat",
    )
    return combat_to_sheet(draft)


async def _run_parts(
    llm: GameMasterLLM, model: str, request: CharacterGenerateRequest, context: GenerationContext
) -> dict[str, Any]:
    parts = context.parts(request.parts)
    result: dict[str, Any] = {}
    sheet = {**request.sheet, "name": request.name or request.sheet.get("name", "")}
    if "profile" in parts or "stats" in parts:
        generated = await _profile_and_stats(llm, model, request, context, parts)
        result = pick_parts(generated, parts)
        sheet.update(result)
    if "items" in parts:
        result.update(await _items(llm, model, sheet, request.prompt, context))
    if "combat" in parts:
        result.update(await _combat(llm, model, sheet, request.prompt, context))
    return result


async def generate_sheet(
    user: User, request: CharacterGenerateRequest, context: GenerationContext
) -> dict[str, Any]:
    """The requested parts of a character sheet (only their keys)."""
    llm, model = _llm(user)
    try:
        return await _run_parts(llm, model, request, context)
    except Exception as exc:
        logger.error("Character generation failed for user %s: %s", user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the character.") from exc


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


async def generate_field(
    user: User, request: CharacterFieldRequest, context: GenerationContext
) -> dict[str, Any]:
    """One field of the form as ``{field: value}``."""
    llm, model = _llm(user)
    try:
        text = await llm.aexecute_simple_task(
            system_prompt=field_system_prompt(context.language),
            user_prompt=build_field_prompt(
                request.field, request.sheet, request.prompt, context.setting, context.known_tags
            ),
            model=model,
            operation="character.generate_field",
        )
    except Exception as exc:
        logger.error("Character field generation failed for user %s: %s", user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the field.") from exc
    value = field_value(request.field, text)
    if not value:
        raise HTTPException(status_code=502, detail="The AI returned no text. Try again.")
    return {request.field: value}
