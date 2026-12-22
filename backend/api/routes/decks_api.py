"""Talewyrd 'My decks' endpoints (K2: manual deck builder, starter cloning, live validation)."""

from __future__ import annotations

from typing import Any, Optional

import uuid6
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes import cards_transfer_api, deck_art_api, deck_cover_api
from backend.api.routes.cards_access import (
    build_user_card_catalog,
    owned_deck,
    require_talewyrd_enabled,
    user_deck_rows,
)
from backend.api.routes.cards_import_flow import own_collection
from backend.api.routes.deck_cover_api import DeckCoverChoice, apply_deck_cover, drop_cover_file
from backend.core.auth import get_current_user
from backend.core.content_rating import (
    is_age_rating_allowed,
    read_age_rating_enforcement,
    read_age_rating_policy,
)
from backend.core.database import get_db
from backend.core.global_settings import read_server_settings
from backend.engine.cards.art import copy_card_art, remove_card_art
from backend.engine.cards.base_card_builders import (
    DEFAULT_AUTHOR,
    DEFAULT_COPYRIGHT,
    DEFAULT_LICENSE,
    DEFAULT_LICENSE_URL,
)
from backend.engine.cards.base_set import STARTER_DECKS
from backend.engine.cards.deck_cover import deck_cover
from backend.engine.cards.default_art import default_deck_cover_url
from backend.engine.cards.models import (
    CardDefinition,
    DeckDefinition,
    DeckEntry,
    RulesVariant,
)
from backend.engine.cards.packages.cleanup import unused_cards
from backend.engine.cards.packages.plan import is_locked_deck
from backend.engine.cards.packages.provenance import deck_source, detach_deck
from backend.engine.cards.validation import validate_deck
from backend.models.card_duel import CardDuel
from backend.models.user import User
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck
from backend.models.user_character import UserCharacter

router = APIRouter(
    prefix="/decks",
    tags=["Talewyrd Decks"],
    dependencies=[Depends(require_talewyrd_enabled)],
)
router.include_router(deck_cover_api.router)
router.include_router(deck_art_api.router)
router.include_router(cards_transfer_api.deck_router)


class DeckEntryPayload(BaseModel):
    card_id: str = Field(min_length=1, max_length=80)
    count: int = Field(ge=1, le=10)


class DeckCreditsPayload(BaseModel):
    author: str = Field(default="", max_length=120)
    copyright: str = Field(default="", max_length=200)
    license: str = Field(default="", max_length=100)
    license_url: str = Field(default="", max_length=500)


class DeckWritePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default="", max_length=500)
    variant: RulesVariant = RulesVariant.STANDARD
    image_style: Optional[str] = Field(default=None, max_length=200)
    cards: list[DeckEntryPayload] = Field(default_factory=list, max_length=60)
    cover: Optional[DeckCoverChoice] = None
    credits: Optional[DeckCreditsPayload] = None


def _merge_credits(
    existing: Optional[dict[str, Any]], incoming: Optional[DeckCreditsPayload]
) -> Optional[dict[str, Any]]:
    if incoming is None:
        return existing
    merged = dict(existing or {})
    merged.update(
        {
            "author": incoming.author.strip(),
            "copyright": incoming.copyright.strip(),
            "license": incoming.license.strip(),
            "license_url": incoming.license_url.strip(),
        }
    )
    return merged


def _deck_def_from_row(row: UserCardDeck) -> DeckDefinition:
    entries = [DeckEntry.model_validate(e) for e in (row.cards or [])]
    return DeckDefinition(
        id=row.id,
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant or RulesVariant.STANDARD.value),
        cards=entries,
        style=row.image_style,
    )


async def _deck_duel_stats(db: AsyncSession, user: User) -> dict[str, dict[str, int]]:
    result = await db.execute(
        select(CardDuel.player_deck_id, CardDuel.status).where(
            CardDuel.user_id == user.id,
            CardDuel.status.in_(["won", "lost"]),
        )
    )
    stats: dict[str, dict[str, int]] = {}
    for deck_id, status in result.all():
        if not deck_id:
            continue
        bucket = stats.setdefault(deck_id, {"wins": 0, "losses": 0})
        if status == "won":
            bucket["wins"] += 1
        elif status == "lost":
            bucket["losses"] += 1
    return stats


def _serialize_deck(
    row: UserCardDeck,
    catalog: dict[str, CardDefinition],
    stats_map: dict[str, dict[str, int]],
) -> dict[str, Any]:
    deck_def = _deck_def_from_row(row)
    validation = validate_deck(deck_def, catalog)
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description or "",
        "variant": deck_def.variant.value,
        "image_style": row.image_style,
        "cover": deck_cover(
            deck_def.cards, catalog, card_id=row.cover_card_id, image_url=row.cover_image_url
        ),
        "cards": [e.model_dump() for e in deck_def.cards],
        "is_starter": False,
        "credits": row.credits,
        "age_rating": (row.credits or {}).get("age_rating")
        if isinstance(row.credits, dict)
        else None,
        "release": row.source_release or row.released_version,
        "locked": is_locked_deck(row, catalog),
        "validation": validation.model_dump(),
        "stats": stats_map.get(row.id, {"wins": 0, "losses": 0}),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_starter(
    deck_def: DeckDefinition,
    catalog: dict[str, CardDefinition],
    stats_map: dict[str, dict[str, int]],
) -> dict[str, Any]:
    validation = validate_deck(deck_def, catalog)
    return {
        "id": deck_def.id,
        "name": deck_def.name,
        "description": deck_def.description,
        "variant": deck_def.variant.value,
        # A starter's ``style`` is its play style, not an image style.
        "image_style": None,
        "cover": deck_cover(deck_def.cards, catalog, image_url=default_deck_cover_url(deck_def.id)),
        "cards": [e.model_dump() for e in deck_def.cards],
        "is_starter": True,
        "age_rating": 12,
        "credits": {
            "author": DEFAULT_AUTHOR,
            "copyright": DEFAULT_COPYRIGHT,
            "license": DEFAULT_LICENSE,
            "license_url": DEFAULT_LICENSE_URL,
        },
        "validation": validation.model_dump(),
        "stats": stats_map.get(deck_def.id, {"wins": 0, "losses": 0}),
        "updated_at": None,
    }


def _ensure_known_cards(
    entries: list[DeckEntryPayload], catalog: dict[str, CardDefinition]
) -> None:
    unknown = [e.card_id for e in entries if e.card_id not in catalog]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown card(s): {', '.join(unknown)}.")


@router.get("")
async def list_decks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    rows = await user_deck_rows(db, current_user)
    stats_map = await _deck_duel_stats(db, current_user)
    server = await read_server_settings(db)
    enforce = read_age_rating_enforcement(server.library_settings)
    max_rating, allow_unrated = read_age_rating_policy(server.library_settings)
    decks = [_serialize_deck(row, catalog, stats_map) for row in rows]
    starters = [_serialize_starter(deck, catalog, stats_map) for deck in STARTER_DECKS.values()]
    if enforce:
        decks = [
            d
            for d in decks
            if is_age_rating_allowed(
                d.get("age_rating"), max_age_rating=max_rating, allow_unrated=allow_unrated
            )
        ]
        starters = [
            d
            for d in starters
            if is_age_rating_allowed(
                d.get("age_rating"), max_age_rating=max_rating, allow_unrated=allow_unrated
            )
        ]
    return {"decks": decks, "starter_decks": starters}


@router.post("/validate")
async def validate_deck_draft(
    payload: DeckWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    deck_def = DeckDefinition(
        id="draft",
        name=payload.name.strip() or "Draft",
        description=payload.description or "",
        variant=payload.variant,
        cards=[DeckEntry(card_id=e.card_id, count=e.count) for e in payload.cards],
    )
    return validate_deck(deck_def, catalog).model_dump()


@router.post("", status_code=201)
async def create_deck(
    payload: DeckWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    _ensure_known_cards(payload.cards, catalog)
    row = UserCardDeck(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        name=payload.name.strip(),
        description=(payload.description or "").strip(),
        variant=payload.variant.value,
        image_style=payload.image_style,
        cards=[e.model_dump() for e in payload.cards],
        credits=_merge_credits(None, payload.credits),
    )
    if payload.cover:
        apply_deck_cover(row, current_user, payload.cover, {e.card_id for e in payload.cards})
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _serialize_deck(row, catalog, {})


@router.post("/from-starter/{starter_id}", status_code=201)
async def clone_starter_deck(
    starter_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    starter = STARTER_DECKS.get(starter_id)
    if starter is None:
        raise HTTPException(status_code=404, detail="Starter deck not found.")
    catalog = await build_user_card_catalog(db, current_user)
    row = UserCardDeck(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        name=starter.name,
        description=starter.description,
        variant=starter.variant.value,
        cards=[e.model_dump() for e in starter.cards],
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _serialize_deck(row, catalog, {})


@router.get("/{deck_id}")
async def get_deck(
    deck_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    row = await owned_deck(db, deck_id, current_user)
    catalog = await build_user_card_catalog(db, current_user)
    stats_map = await _deck_duel_stats(db, current_user)
    return _serialize_deck(row, catalog, stats_map)


@router.put("/{deck_id}")
async def update_deck(
    deck_id: str,
    payload: DeckWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    row = await owned_deck(db, deck_id, current_user)
    catalog = await build_user_card_catalog(db, current_user)
    if is_locked_deck(row, catalog):
        raise HTTPException(
            status_code=403, detail="This deck is an original. Make a copy to change it."
        )
    _ensure_known_cards(payload.cards, catalog)
    if row.source_hash:
        detach_deck(row, current_user.username)
    row.name = payload.name.strip()
    row.description = (payload.description or "").strip()
    row.variant = payload.variant.value
    row.image_style = payload.image_style
    row.cards = [e.model_dump() for e in payload.cards]
    row.credits = _merge_credits(row.credits, payload.credits)
    unused_cover = None
    if payload.cover:
        card_ids = {e.card_id for e in payload.cards}
        unused_cover = apply_deck_cover(row, current_user, payload.cover, card_ids)
    await db.commit()
    drop_cover_file(current_user, unused_cover)
    await db.refresh(row)
    stats_map = await _deck_duel_stats(db, current_user)
    return _serialize_deck(row, catalog, stats_map)


@router.post("/{deck_id}/duplicate", status_code=201)
async def duplicate_deck(
    deck_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """An own deck to change freely; a copy of an installed deck names its source."""
    source = await owned_deck(db, deck_id, current_user)
    catalog = await build_user_card_catalog(db, current_user)
    credits = {
        **(source.credits or {}),
        "author": current_user.username,
        "based_on": deck_source(source),
    }
    row = UserCardDeck(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        name=f"{source.name} (Copy)"[:120],
        description=source.description,
        variant=source.variant,
        image_style=source.image_style,
        cards=[dict(entry) for entry in source.cards or []],
        cover_card_id=source.cover_card_id,
        cover_image_url=copy_card_art(current_user.id, source.cover_image_url),
        credits=credits if source.credits or source.source_hash else None,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _serialize_deck(row, catalog, {})


async def _unused_cards(db: AsyncSession, row: UserCardDeck, user: User) -> list[UserCard]:
    own = await own_collection(db, user)
    return await run_in_threadpool(unused_cards, row, own)


@router.get("/{deck_id}/unused-cards")
async def get_unused_cards(
    deck_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Installed cards that no deck would use any more without this one."""
    row = await owned_deck(db, deck_id, current_user)
    cards = await _unused_cards(db, row, current_user)
    return {
        "cards": [
            {"id": card.card_id, "name": (card.definition or {}).get("name") or card.card_id}
            for card in cards
        ]
    }


@router.delete("/{deck_id}", status_code=204)
async def delete_deck(
    deck_id: str,
    remove_cards: bool = Query(default=False, description="Also delete its unused cards"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    row = await owned_deck(db, deck_id, current_user)
    chars = await db.execute(
        select(UserCharacter).where(
            UserCharacter.user_id == current_user.id,
            UserCharacter.favorite_deck_id == deck_id,
        )
    )
    for char in chars.scalars():
        char.favorite_deck_id = None
    user_id = current_user.id
    cover_url = row.cover_image_url
    cards = await _unused_cards(db, row, current_user) if remove_cards else []
    art = [card.image_url for card in cards if card.image_url]
    for item in (row, *cards):
        await db.delete(item)
    await db.commit()
    drop_cover_file(current_user, cover_url)
    for url in art:
        remove_card_art(user_id, url)
