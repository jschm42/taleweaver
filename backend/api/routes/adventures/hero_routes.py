"""Heroes a player can start an adventure with.

``GET /{template_id}/heroes``: the kinds on offer (``hero_sources``), preselected hero and one
card per hero (the adventure's characters and, with own characters allowed, the player's
library characters) with the detail view's profile texts, talents, special actions and starting
items (``hero_details.py``, ``hero_card_items.py``). ``playable`` is false for an adventure without the characters it offers;
the player may then start as the Ghost (``hero_id`` ``GHOST``). The session start takes the
chosen id as ``hero_id``.

``POST /{template_id}/heroes/generate`` and ``/heroes/idea``: AI help for a new own character
created on the selection screen, shaped by what a player may know of the adventure (title,
tone, teaser; ``sheet_generator.player_setting``) and in its language. Profile and stats only;
nothing is stored (the client saves the character to the library, then starts with it).
Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.hero_card_items import attach_hero_items
from backend.api.routes.adventures.library_hero_flow import can_redraw_portrait, library_cards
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
from backend.engine.characters.hero_choice import hero_choices
from backend.engine.characters.presets import hero_data
from backend.engine.characters.roster import load_roster
from backend.engine.characters.sheet_generator import player_setting
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

router = APIRouter(tags=["Sessions"])


class NewHeroGenerateRequest(CharacterGenerateRequest):
    use_setting: bool = True


class NewHeroIdeaRequest(CharacterIdeaRequest):
    use_setting: bool = True


async def playable_adventure(db: AsyncSession, template_id: str, user: User) -> AdventureTemplate:
    adventure = await db.get(AdventureTemplate, template_id)
    # Same access rule as the session start: the owner, or anyone once the adventure is ready.
    if not adventure or (adventure.owner_id != user.id and not adventure.is_ready):
        raise HTTPException(status_code=404, detail="Adventure not found.")
    return adventure


async def _new_hero_context(
    db: AsyncSession, template_id: str, user: User, use_setting: bool
) -> GenerationContext:
    adventure = await playable_adventure(db, template_id, user)
    _, selection = hero_data(adventure)
    if not selection["allow_library"]:
        raise HTTPException(status_code=403, detail="This adventure offers no own characters.")
    return GenerationContext(
        language=adventure.language or "English",
        setting=player_setting(adventure) if use_setting else "",
        known_tags=selection["known_tags"],
    )


@router.get("/{template_id}/heroes")
async def list_heroes(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adventure = await playable_adventure(db, template_id, current_user)
    characters, selection = await load_roster(db, adventure)
    choices = hero_choices(
        adventure,
        characters,
        selection,
        await library_cards(db, adventure, current_user),
        can_redraw_portrait(current_user),
    )
    return await attach_hero_items(db, adventure.id, choices, characters, selection)


@router.post("/{template_id}/heroes/generate")
async def generate_new_hero(
    template_id: str,
    payload: NewHeroGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    context = await _new_hero_context(db, template_id, current_user, payload.use_setting)
    return await generate_sheet(current_user, payload, context)


@router.post("/{template_id}/heroes/idea", response_model=CharacterIdeaResponse)
async def suggest_new_hero_idea(
    template_id: str,
    payload: NewHeroIdeaRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CharacterIdeaResponse:
    context = await _new_hero_context(db, template_id, current_user, payload.use_setting)
    return await suggest_idea(current_user, payload, context)
