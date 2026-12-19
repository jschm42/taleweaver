"""Single-card designer, AI generator, duplicate, and delete endpoints for Talewyrd.

Artwork drafts of the designer: ``cards_art_draft_api.py``.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

import uuid6
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.templates import _small_model_choice
from backend.api.routes.cards_access import (
    build_user_card_catalog,
    card_item_payload,
    deck_usage_map,
    user_deck_rows,
)
from backend.core.auth import get_current_user
from backend.core.content_credits import resolve_content_credits
from backend.core.database import get_db
from backend.core.llm_router import GameMasterLLM
from backend.engine.cards.art import card_art_draft_dir, deck_art_dir, remove_card_art
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_content import CardContent, CardContentError, card_from_content
from backend.engine.cards.card_generator import (
    CARD_IDEA_SYSTEM_PROMPT,
    CARD_SYSTEM_PROMPT,
    MAX_CARD_ID_LENGTH,
    MAX_CARD_PROMPT_LENGTH,
    CardDraftSchema,
    build_card_idea_prompt,
    build_card_prompt,
    clean_card_idea,
    normalize_card_draft,
    slugify_card_id,
)
from backend.engine.cards.models import (
    MAX_EMBER,
    CardDefinition,
    CardKind,
    Rarity,
)
from backend.engine.cards.rules_text import evaluate_card_budget, render_rules_text
from backend.models.user import User
from backend.models.user_card import UserCard
from backend.utils.image_drafts import adopt_image_draft

logger = logging.getLogger(__name__)

router = APIRouter()

_CUSTOM_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_]{1,63}$")


class CardWritePayload(CardContent):
    id: Optional[str] = Field(default=None, max_length=MAX_CARD_ID_LENGTH)
    # A generated artwork draft to keep as the card's image (cards_art_draft_api.py).
    art_draft_url: Optional[str] = Field(default=None, max_length=500)


class CardIdeaPayload(BaseModel):
    prompt: str = Field(default="", max_length=MAX_CARD_PROMPT_LENGTH)
    name: str = Field(default="", max_length=80)
    kind: Optional[CardKind] = None
    rarity: Optional[Rarity] = None


class CardGeneratePayload(BaseModel):
    prompt: str = Field(default="", max_length=MAX_CARD_PROMPT_LENGTH)
    name: str = Field(default="", max_length=80)
    kind: Optional[CardKind] = None
    rarity: Optional[Rarity] = None
    min_cost: int = Field(default=0, ge=0, le=MAX_EMBER)
    max_cost: int = Field(default=MAX_EMBER, ge=0, le=MAX_EMBER)


def small_llm(user: User) -> tuple[GameMasterLLM, str]:
    provider, model = _small_model_choice(user)
    try:
        return GameMasterLLM(user=user, provider=provider, model_category="small"), model
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="No language model is set up for AI generation."
        ) from exc


def _written_card(
    payload: CardWritePayload,
    card_id: str,
    *,
    origin: str = "own",
    image_url: Optional[str] = None,
) -> CardDefinition:
    try:
        return card_from_content(payload, card_id, origin=origin, image_url=image_url)
    except CardContentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _owned_card_row(db: AsyncSession, card_id: str, user: User) -> Optional[UserCard]:
    res = await db.execute(
        select(UserCard).where(UserCard.user_id == user.id, UserCard.card_id == card_id)
    )
    return res.scalars().first()


def _adopt_art_draft(user: User, draft_url: Optional[str]) -> Optional[str]:
    """Move the chosen artwork draft into the user's card art; None when none was chosen."""
    if not draft_url:
        return None
    url = adopt_image_draft(card_art_draft_dir(user.id), draft_url, deck_art_dir(user.id))
    if url is None:
        raise HTTPException(
            status_code=404,
            detail="The artwork draft is no longer available. Generate it again.",
        )
    return url


async def _usage_for(db: AsyncSession, user: User, card_id: str) -> list[dict[str, str]]:
    decks = await user_deck_rows(db, user)
    return deck_usage_map(decks).get(card_id, [])


@router.post("/idea")
async def suggest_card_idea(
    payload: CardIdeaPayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    llm, model = small_llm(current_user)
    try:
        text = await llm.aexecute_simple_task(
            system_prompt=CARD_IDEA_SYSTEM_PROMPT,
            user_prompt=build_card_idea_prompt(
                payload.prompt,
                name=payload.name,
                kind=payload.kind,
                rarity=payload.rarity,
            ),
            model=model,
        )
    except Exception as exc:
        logger.error("Card idea failed for user %s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to write a card idea.") from exc
    return {"text": clean_card_idea(text)}


@router.post("/generate")
async def generate_card_draft(
    payload: CardGeneratePayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    llm, model = small_llm(current_user)
    try:
        draft = await llm.aexecute_complex_task(
            CARD_SYSTEM_PROMPT,
            build_card_prompt(
                payload.prompt,
                name=payload.name,
                kind=payload.kind,
                min_cost=payload.min_cost,
                max_cost=payload.max_cost,
                rarity=payload.rarity,
            ),
            CardDraftSchema,
            model,
            operation="cards.generate",
        )
    except Exception as exc:
        logger.error("Card generation failed for user %s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the card.") from exc
    card = normalize_card_draft(draft)
    return {
        "definition": card.model_dump(),
        "budget": evaluate_card_budget(card).model_dump(),
    }


async def create_custom_card(
    payload: CardWritePayload,
    db: AsyncSession,
    current_user: User,
) -> dict[str, Any]:
    """Validate and persist a new custom card for ``current_user``."""
    catalog = await build_user_card_catalog(db, current_user)
    requested_id = (payload.id or "").strip().upper()
    if requested_id:
        if not _CUSTOM_ID_RE.match(requested_id):
            raise HTTPException(
                status_code=400,
                detail="Card ID must be 2-64 characters using A-Z, 0-9, and underscores.",
            )
        if requested_id in catalog:
            raise HTTPException(
                status_code=409,
                detail=f"A card with ID '{requested_id}' already exists.",
            )
        card_id = requested_id
    else:
        card_id = slugify_card_id(payload.name, set(catalog.keys()))

    card = _written_card(payload, card_id)
    card.image_url = _adopt_art_draft(current_user, payload.art_draft_url)
    row = UserCard(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        card_id=card.id,
        set_label=card.set_id,
        definition=card.model_dump(exclude={"image_url"}),
        origin=card.origin,
        image_style=card.image_style,
        image_url=card.image_url,
    )
    db.add(row)
    await db.commit()
    return card_item_payload(card, [])


@router.put("/{card_id}")
async def update_card(
    card_id: str,
    payload: CardWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if card_id in BASE_SET_CARDS:
        raise HTTPException(
            status_code=403,
            detail="Base set cards are read-only. Duplicate the card to edit a copy.",
        )
    row = await _owned_card_row(db, card_id, current_user)
    if row is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    if (row.origin or "own") == "base":
        raise HTTPException(
            status_code=403,
            detail="Base set cards are read-only. Duplicate the card to edit a copy.",
        )

    card = _written_card(
        payload,
        card_id,
        origin=row.origin or "own",
        image_url=row.image_url,
    )
    old_image_url = row.image_url
    new_image_url = _adopt_art_draft(current_user, payload.art_draft_url)
    if new_image_url:
        card.image_url = new_image_url
        row.image_url = new_image_url
    row.set_label = card.set_id
    row.image_style = card.image_style
    row.definition = card.model_dump(exclude={"image_url"})
    await db.commit()
    if new_image_url and old_image_url:
        remove_card_art(current_user.id, old_image_url)
    return card_item_payload(card, await _usage_for(db, current_user, card.id))


@router.post("/{card_id}/duplicate", status_code=201)
async def duplicate_card(
    card_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    source = catalog.get(card_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Card not found.")

    new_id = slugify_card_id(source.name, set(catalog.keys()))
    dup = source.model_copy(
        deep=True,
        update={
            "id": new_id,
            "name": f"{source.name} (Copy)"[:80],
            "set_id": "OWN" if source.origin == "base" else source.set_id,
            "origin": "own",
            "author": current_user.username,
            "version": "1.0",
            "image_url": None,
        },
    )
    if source.origin == "base":
        credits = resolve_content_credits(current_user.game_settings)
        dup.copyright = credits.copyright or None
        dup.license = credits.license or None
        dup.license_url = credits.license_url or None
    dup.rules_text = render_rules_text(dup)
    row = UserCard(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        card_id=dup.id,
        set_label=dup.set_id,
        definition=dup.model_dump(exclude={"image_url"}),
        origin="own",
        image_style=dup.image_style,
        image_url=None,
    )
    db.add(row)
    await db.commit()
    return card_item_payload(dup, [])


@router.delete("/{card_id}", status_code=204)
async def delete_card(
    card_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    if card_id in BASE_SET_CARDS:
        raise HTTPException(status_code=403, detail="Base set cards cannot be deleted.")
    row = await _owned_card_row(db, card_id, current_user)
    if row is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    if (row.origin or "own") == "base":
        raise HTTPException(status_code=403, detail="Base set cards cannot be deleted.")

    old_image_url = row.image_url
    decks = await user_deck_rows(db, current_user)
    for deck in decks:
        entries = list(deck.cards or [])
        filtered = [entry for entry in entries if entry.get("card_id") != card_id]
        if len(filtered) != len(entries):
            deck.cards = filtered
    await db.delete(row)
    await db.commit()
    if old_image_url:
        remove_card_art(current_user.id, old_image_url)
    return Response(status_code=204)
