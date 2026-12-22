"""Talewyrd 'My cards' endpoints (K2: read base set & own cards, add cards to decks)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes import (
    cards_arenas_api,
    cards_art_draft_api,
    cards_designer_api,
    cards_library_api,
    cards_originals_api,
    cards_transfer_api,
)
from backend.api.routes.cards_access import (
    build_user_card_catalog,
    card_item_payload,
    deck_usage_map,
    owned_deck,
    require_talewyrd_enabled,
)
from backend.api.routes.cards_import_flow import own_collection
from backend.api.routes.deck_art_api import (
    COLLECTION_JOB_KEY,
    deck_art_jobs,
    ensure_t2i_ready,
    launch_card_art_job,
)
from backend.core.auth import get_current_user
from backend.core.content_rating import (
    is_age_rating_allowed,
    read_age_rating_enforcement,
    read_age_rating_policy,
)
from backend.core.database import get_db
from backend.core.global_settings import read_server_settings
from backend.engine.cards.models import (
    MAX_COPIES_PER_CARD,
    DeckDefinition,
    DeckEntry,
    Rarity,
    RulesVariant,
)
from backend.engine.cards.packages.plan import is_locked_deck
from backend.engine.cards.validation import validate_deck
from backend.models.user import User
from backend.models.user_card_deck import UserCardDeck

router = APIRouter(
    prefix="/cards",
    tags=["Talewyrd Cards"],
    dependencies=[Depends(require_talewyrd_enabled)],
)
# Fixed paths first, before /cards/{card_id}/...
router.include_router(cards_arenas_api.router)
router.include_router(cards_transfer_api.router)
router.include_router(cards_library_api.router)
router.include_router(cards_designer_api.router)
router.include_router(cards_originals_api.router)
router.include_router(cards_art_draft_api.router)


class AddCardToDecksPayload(BaseModel):
    deck_ids: list[str] = Field(min_length=1, max_length=30)


class GenerateCardsImagesPayload(BaseModel):
    card_ids: list[str] = Field(min_length=1, max_length=200)
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"
    overwrite_existing: bool = False


def _row_to_deck_def(row: UserCardDeck) -> DeckDefinition:
    entries = [DeckEntry.model_validate(e) for e in (row.cards or [])]
    return DeckDefinition(
        id=row.id,
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant or RulesVariant.STANDARD.value),
        cards=entries,
        style=row.image_style,
    )


@router.get("")
async def list_cards(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    own = await own_collection(db, current_user)
    catalog = own.catalog
    usage = deck_usage_map(own.decks)

    def serialized() -> list[dict[str, Any]]:
        return [
            card_item_payload(card, usage.get(cid, []), row=own.cards.get(cid))
            for cid, card in catalog.items()
        ]

    items = await run_in_threadpool(serialized)
    server = await read_server_settings(db)
    if read_age_rating_enforcement(server.library_settings):
        max_rating, allow_unrated = read_age_rating_policy(server.library_settings)
        items = [
            item
            for item in items
            if is_age_rating_allowed(
                item["definition"].get("age_rating"),
                max_age_rating=max_rating,
                allow_unrated=allow_unrated,
            )
        ]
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


@router.post("", status_code=201)
async def create_card(
    payload: cards_designer_api.CardWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await cards_designer_api.create_custom_card(payload, db, current_user)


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
        else [
            cid
            for cid in valid_ids
            if not (
                catalog[cid].image_url
                and (catalog[cid].origin != "base" or catalog[cid].personal_art)
            )
        ]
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
    own = await own_collection(db, current_user)
    card = own.catalog.get(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    usage = deck_usage_map(own.decks)
    return card_item_payload(card, usage.get(card_id, []), row=own.cards.get(card_id))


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
        if is_locked_deck(deck, catalog):
            results.append(
                {
                    "deck_id": deck.id,
                    "deck_name": deck.name,
                    "added": False,
                    "reason": "This deck is an original. Make a copy to change it.",
                }
            )
            continue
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
