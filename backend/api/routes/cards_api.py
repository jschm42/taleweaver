"""Talewyrd 'My cards' endpoints (K2: read base set & own cards, add cards to decks)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import (
    build_user_card_catalog,
    owned_deck,
    require_talewyrd_enabled,
    user_deck_rows,
)
from backend.api.routes.deck_art_api import (
    COLLECTION_JOB_KEY,
    deck_art_jobs,
    ensure_t2i_ready,
    launch_card_art_job,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.models import (
    MAX_COPIES_PER_CARD,
    CardDefinition,
    DeckDefinition,
    DeckEntry,
    DieDefinition,
    Rarity,
    RulesVariant,
    default_dice_bag,
)
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.validation import validate_deck
from backend.models.user import User
from backend.models.user_card_deck import UserCardDeck

router = APIRouter(
    prefix="/cards",
    tags=["Talewyrd Cards"],
    dependencies=[Depends(require_talewyrd_enabled)],
)


class AddCardToDecksPayload(BaseModel):
    deck_ids: list[str] = Field(min_length=1, max_length=30)


class GenerateCardsImagesPayload(BaseModel):
    card_ids: list[str] = Field(min_length=1, max_length=200)
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"
    overwrite_existing: bool = False


def _deck_usage_map(decks: list[UserCardDeck]) -> dict[str, list[dict[str, str]]]:
    usage: dict[str, list[dict[str, str]]] = {}
    for deck in decks:
        seen: set[str] = set()
        for entry in deck.cards or []:
            cid = str(entry.get("card_id") or "")
            if cid and cid not in seen:
                seen.add(cid)
                usage.setdefault(cid, []).append({"id": deck.id, "name": deck.name})
    return usage


def _card_item(card: CardDefinition, used_in: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "id": card.id,
        "definition": card.model_dump(),
        "budget": evaluate_card_budget(card).model_dump(),
        "used_in_decks": used_in,
        "readonly": card.origin == "base",
    }


def _row_to_deck_def(row: UserCardDeck) -> DeckDefinition:
    entries = [DeckEntry.model_validate(e) for e in (row.cards or [])]
    dice = [DieDefinition.model_validate(d) for d in (row.dice_bag or [])] or default_dice_bag()
    return DeckDefinition(
        id=row.id,
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant or RulesVariant.STANDARD.value),
        cards=entries,
        dice_bag=dice,
        style=row.image_style,
    )


@router.get("")
async def list_cards(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    decks = await user_deck_rows(db, current_user)
    usage = _deck_usage_map(decks)
    items = [_card_item(card, usage.get(cid, [])) for cid, card in catalog.items()]
    sets = sorted({card.set_id for card in catalog.values()})
    origins = sorted({card.origin for card in catalog.values()})
    keywords = sorted({kw.split(":", 1)[0] for card in catalog.values() for kw in card.keywords})
    return {
        "cards": items,
        "sets": sets,
        "origins": origins,
        "keywords": keywords,
        "rarities": [r.value for r in Rarity],
    }


@router.post("/generate-images", status_code=202)
async def start_cards_image_generation(
    payload: GenerateCardsImagesPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    existing = deck_art_jobs.running_for_deck(current_user.id, COLLECTION_JOB_KEY)
    if existing is not None:
        return {"job": existing.model_dump()}

    catalog = await build_user_card_catalog(db, current_user)
    deduped = dict.fromkeys(cid.strip() for cid in payload.card_ids if cid.strip())
    valid_ids = [cid for cid in deduped if cid in catalog]
    if not valid_ids:
        raise HTTPException(
            status_code=400,
            detail="No matching cards found in your collection.",
        )

    target_ids = (
        valid_ids
        if payload.overwrite_existing
        else [cid for cid in valid_ids if not catalog[cid].image_url]
    )
    if not target_ids:
        raise HTTPException(
            status_code=400,
            detail="All selected cards already have artwork.",
        )

    ensure_t2i_ready(current_user, payload.quality)
    style = (payload.image_style or "").strip() or None
    job = launch_card_art_job(
        current_user.id,
        COLLECTION_JOB_KEY,
        target_ids,
        style,
        payload.quality,
        payload.overwrite_existing,
    )
    return {"job": job.model_dump()}


@router.get("/generate-images/status")
async def get_cards_image_generation_status(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    job = deck_art_jobs.latest_for_deck(current_user.id, COLLECTION_JOB_KEY)
    return {"job": job.model_dump() if job else None}


@router.post("/generate-images/cancel")
async def cancel_cards_image_generation(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    job = deck_art_jobs.running_for_deck(current_user.id, COLLECTION_JOB_KEY)
    if job is not None:
        deck_art_jobs.request_cancel(job.job_id)
    latest = deck_art_jobs.latest_for_deck(current_user.id, COLLECTION_JOB_KEY)
    return {"job": latest.model_dump() if latest else None}


@router.get("/{card_id}")
async def get_card(
    card_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    card = catalog.get(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    decks = await user_deck_rows(db, current_user)
    usage = _deck_usage_map(decks)
    return _card_item(card, usage.get(card_id, []))


@router.post("/{card_id}/add-to-decks")
async def add_card_to_decks(
    card_id: str,
    payload: AddCardToDecksPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    card = catalog.get(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")

    results: list[dict[str, Any]] = []
    for deck_id in dict.fromkeys(payload.deck_ids):
        deck = await owned_deck(db, deck_id, current_user)
        entries = list(deck.cards or [])
        existing = next((e for e in entries if e.get("card_id") == card_id), None)
        if existing is not None:
            current_count = int(existing.get("count") or 0)
            if current_count >= MAX_COPIES_PER_CARD:
                results.append(
                    {
                        "deck_id": deck.id,
                        "deck_name": deck.name,
                        "added": False,
                        "reason": f"Already has {MAX_COPIES_PER_CARD} copies.",
                    }
                )
                continue
            existing["count"] = current_count + 1
        else:
            entries.append({"card_id": card_id, "count": 1})
        deck.cards = entries
        validation = validate_deck(_row_to_deck_def(deck), catalog)
        results.append(
            {
                "deck_id": deck.id,
                "deck_name": deck.name,
                "added": True,
                "validation": validation.model_dump(),
            }
        )
    await db.commit()
    return {"card_id": card_id, "results": results}
