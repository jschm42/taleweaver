"""Single-card designer, AI generator, duplicate, delete, and artwork endpoints for Talewyrd."""

from __future__ import annotations

import logging
import re
from typing import Any, Literal, Optional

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
from backend.api.routes.deck_art_api import (
    COLLECTION_JOB_KEY,
    ensure_t2i_ready,
    generate_and_persist_card_art,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.llm_router import GameMasterLLM
from backend.engine.cards.art import remove_card_art
from backend.engine.cards.base_set import BASE_SET_CARDS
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
    AbilityBlock,
    CardDefinition,
    CardKind,
    EffectType,
    Rarity,
    parse_keyword,
)
from backend.engine.cards.rules_text import evaluate_card_budget, render_rules_text
from backend.models.user import User
from backend.models.user_card import UserCard

logger = logging.getLogger(__name__)

router = APIRouter()

_CUSTOM_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_]{1,63}$")
_VALUED_KEYWORDS = {"TOUGH", "SPARK"}


class CardWritePayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=MAX_CARD_ID_LENGTH)
    set_id: str = Field(default="OWN", max_length=80)
    name: str = Field(min_length=1, max_length=80)
    kind: CardKind
    cost: int = Field(ge=0, le=MAX_EMBER)
    might: int = Field(default=0, ge=0, le=20)
    endurance: int = Field(default=0, ge=0, le=30)
    duration: Optional[int] = Field(default=None, ge=1, le=10)
    keywords: list[str] = Field(default_factory=list, max_length=8)
    abilities: list[AbilityBlock] = Field(default_factory=list, max_length=5)
    flavor: str = Field(default="", max_length=400)
    rarity: Rarity = Rarity.COMMON
    author: Optional[str] = Field(default=None, max_length=120)
    copyright: Optional[str] = Field(default=None, max_length=200)
    version: str = Field(default="1.0", max_length=32)
    image_style: Optional[str] = Field(default=None, max_length=200)
    image_prompt: Optional[str] = Field(default=None, max_length=1500)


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


class GenerateSingleCardImagePayload(BaseModel):
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"
    image_prompt: Optional[str] = Field(default=None, max_length=1500)


def _small_llm(user: User) -> tuple[GameMasterLLM, str]:
    provider, model = _small_model_choice(user)
    try:
        return GameMasterLLM(user=user, provider=provider, model_category="small"), model
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="No language model is set up for AI generation."
        ) from exc


def _normalize_keywords(raw_keywords: list[str]) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw in raw_keywords:
        try:
            kw, val = parse_keyword(raw)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid keyword '{raw}'.") from exc
        if kw.value in seen:
            continue
        seen.add(kw.value)
        clean.append(f"{kw.value}:{val}" if kw.value in _VALUED_KEYWORDS else kw.value)
    return clean


def _normalize_abilities(abilities: list[AbilityBlock]) -> list[AbilityBlock]:
    normalized: list[AbilityBlock] = []
    for ab in abilities:
        keyword: Optional[str] = None
        if ab.effect is EffectType.GRANT_KEYWORD:
            if not ab.keyword or not ab.keyword.strip():
                raise HTTPException(
                    status_code=400, detail="GRANT_KEYWORD ability requires a keyword."
                )
            keyword = _normalize_keywords([ab.keyword])[0]
        normalized.append(ab.model_copy(update={"keyword": keyword}))
    return normalized


def _normalize_write_card(
    payload: CardWritePayload,
    card_id: str,
    *,
    origin: str = "own",
    existing_image_url: Optional[str] = None,
) -> CardDefinition:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Card name is required.")
    is_fighter = payload.kind is CardKind.FIGHTER
    if is_fighter and payload.endurance < 1:
        raise HTTPException(status_code=400, detail="Fighters must have Endurance of at least 1.")
    might = payload.might if is_fighter else 0
    endurance = payload.endurance if is_fighter else 0
    duration = payload.duration if payload.kind is CardKind.SEAL else None
    keywords = _normalize_keywords(payload.keywords)
    abilities = _normalize_abilities(payload.abilities)

    card = CardDefinition(
        id=card_id,
        set_id=payload.set_id.strip() or "OWN",
        name=name,
        kind=payload.kind,
        cost=payload.cost,
        might=might,
        endurance=endurance,
        duration=duration,
        keywords=keywords,
        abilities=abilities,
        flavor=payload.flavor.strip(),
        rarity=payload.rarity,
        origin=origin,
        author=(payload.author or "").strip() or None,
        copyright=(payload.copyright or "").strip() or None,
        version=(payload.version or "").strip() or "1.0",
        image_style=(payload.image_style or "").strip() or None,
        image_url=existing_image_url,
        image_prompt=(payload.image_prompt or "").strip() or None,
    )
    card.rules_text = render_rules_text(card)
    return card


async def _owned_card_row(db: AsyncSession, card_id: str, user: User) -> Optional[UserCard]:
    res = await db.execute(
        select(UserCard).where(UserCard.user_id == user.id, UserCard.card_id == card_id)
    )
    return res.scalars().first()


async def _usage_for(db: AsyncSession, user: User, card_id: str) -> list[dict[str, str]]:
    decks = await user_deck_rows(db, user)
    return deck_usage_map(decks).get(card_id, [])


@router.post("/idea")
async def suggest_card_idea(
    payload: CardIdeaPayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    llm, model = _small_llm(current_user)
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
    llm, model = _small_llm(current_user)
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

    card = _normalize_write_card(payload, card_id)
    row = UserCard(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        card_id=card.id,
        set_label=card.set_id,
        definition=card.model_dump(exclude={"image_url"}),
        origin=card.origin,
        image_style=card.image_style,
        image_url=None,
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

    card = _normalize_write_card(
        payload,
        card_id,
        origin=row.origin or "own",
        existing_image_url=row.image_url,
    )
    row.set_label = card.set_id
    row.image_style = card.image_style
    row.definition = card.model_dump(exclude={"image_url"})
    await db.commit()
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


@router.post("/{card_id}/generate-image")
async def generate_single_card_image(
    card_id: str,
    payload: GenerateSingleCardImagePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ensure_t2i_ready(current_user, payload.quality)
    catalog = await build_user_card_catalog(db, current_user)
    card = catalog.get(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")

    work_card = card.model_copy(deep=True)
    if payload.image_prompt is not None:
        work_card.image_prompt = payload.image_prompt.strip() or None
        row = await _owned_card_row(db, card_id, current_user)
        if row is not None and (row.origin or "own") != "base":
            row.definition = {**(row.definition or {}), "image_prompt": work_card.image_prompt}
            await db.commit()

    style = (
        payload.image_style.strip() or None
        if payload.image_style is not None
        else work_card.image_style
    )
    result = await generate_and_persist_card_art(
        db,
        current_user,
        COLLECTION_JOB_KEY,
        work_card,
        style=style,
        quality=payload.quality,
    )
    if result.status != "generated":
        raise HTTPException(
            status_code=502,
            detail=result.error or "Failed to generate card artwork.",
        )

    fresh_catalog = await build_user_card_catalog(db, current_user)
    updated = fresh_catalog.get(card_id, work_card)
    return card_item_payload(updated, await _usage_for(db, current_user, card_id))
