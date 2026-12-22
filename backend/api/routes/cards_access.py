"""Access guards, feature toggle check, and card catalog helpers for Talewyrd routes."""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.global_settings import read_server_settings
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.default_art import default_card_art_url
from backend.engine.cards.feature import is_talewyrd_enabled
from backend.engine.cards.models import (
    CardDefinition,
    DeckDefinition,
    DeckEntry,
    RulesVariant,
)
from backend.engine.cards.packages.provenance import OWN_PROMPT_KEY, card_status, has_personal_art
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.state import MatchState
from backend.models.card_duel import CardDuel
from backend.models.user import User
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck

logger = logging.getLogger(__name__)


async def require_talewyrd_enabled(db: AsyncSession = Depends(get_db)) -> None:
    """Reject Talewyrd API calls while the experimental feature switch is disabled."""
    server = await read_server_settings(db)
    if not is_talewyrd_enabled(server.game_settings):
        raise HTTPException(
            status_code=403,
            detail="TaleClash is currently disabled in server settings.",
        )


async def owned_deck(db: AsyncSession, deck_id: str, user: User) -> UserCardDeck:
    """Return a deck owned by ``user`` or raise 404."""
    result = await db.execute(
        select(UserCardDeck).where(UserCardDeck.id == deck_id, UserCardDeck.user_id == user.id)
    )
    deck = result.scalars().first()
    if not deck:
        raise HTTPException(status_code=404, detail="Deck not found.")
    return deck


async def owned_duel(db: AsyncSession, duel_id: str, user: User) -> CardDuel:
    """Return a duel owned by ``user`` or raise 404."""
    result = await db.execute(
        select(CardDuel).where(CardDuel.id == duel_id, CardDuel.user_id == user.id)
    )
    duel = result.scalars().first()
    if not duel:
        raise HTTPException(status_code=404, detail="Duel not found.")
    return duel


def _apply_own_prompt(card: CardDefinition, row: UserCard) -> None:
    """The prompt of the player's own picture for an original."""
    prompt = (row.definition or {}).get(OWN_PROMPT_KEY)
    if isinstance(prompt, str) and prompt.strip():
        card.image_prompt = prompt.strip()


async def build_user_card_catalog(db: AsyncSession, user: User) -> dict[str, CardDefinition]:
    """Merge the read-only Talewyrd Core base set with the user's own cards."""
    catalog: dict[str, CardDefinition] = {}
    for cid, card in BASE_SET_CARDS.items():
        copy = card.model_copy(deep=True)
        copy.image_url = default_card_art_url(cid)
        catalog[cid] = copy
    result = await db.execute(select(UserCard).where(UserCard.user_id == user.id))
    for row in result.scalars():
        if row.card_id in BASE_SET_CARDS and (row.origin or "own") == "base":
            base_card = BASE_SET_CARDS[row.card_id].model_copy(deep=True)
            base_card.image_url = row.image_url or default_card_art_url(row.card_id)
            base_card.personal_art = bool(row.image_url)
            base_card.image_style = row.image_style
            _apply_own_prompt(base_card, row)
            catalog[base_card.id] = base_card
            continue
        try:
            card = CardDefinition.model_validate(
                {
                    **(row.definition or {}),
                    "id": row.card_id,
                    "origin": row.origin or "own",
                    "set_id": row.set_label or (row.definition or {}).get("set_id") or "OWN",
                    "image_style": row.image_style,
                    "image_url": row.image_url,
                }
            )
        except Exception as exc:
            logger.warning("Skipping invalid user card '%s': %s", row.card_id, exc)
            continue
        _apply_own_prompt(card, row)
        card.personal_art = has_personal_art(row, card)
        catalog[card.id] = card
    return catalog


async def user_deck_rows(db: AsyncSession, user: User) -> list[UserCardDeck]:
    result = await db.execute(
        select(UserCardDeck)
        .where(UserCardDeck.user_id == user.id)
        .order_by(UserCardDeck.updated_at.desc())
    )
    return list(result.scalars())


def deck_usage_map(decks: list[UserCardDeck]) -> dict[str, list[dict[str, str]]]:
    """Map each card id to the user decks referencing it."""
    usage: dict[str, list[dict[str, str]]] = {}
    for deck in decks:
        seen: set[str] = set()
        for entry in deck.cards or []:
            cid = str(entry.get("card_id") or "")
            if cid and cid not in seen:
                seen.add(cid)
                usage.setdefault(cid, []).append({"id": deck.id, "name": deck.name})
    return usage


def card_item_payload(
    card: CardDefinition, used_in: list[dict[str, str]], *, row: Optional[UserCard] = None
) -> dict[str, Any]:
    """Serialize one card catalog entry; ``row`` is the player's row of an own or installed card."""
    status = card_status(row, card)
    return {
        "id": card.id,
        "definition": card.model_dump(),
        "budget": evaluate_card_budget(card).model_dump(),
        "used_in_decks": used_in,
        # Core cards cannot be deleted or exported; locked ones only be changed in a copy.
        "readonly": card.origin == "base",
        "state": status.state.value,
        "locked": status.locked,
        "art_editable": status.art_editable,
        "released_version": row.released_version if row else None,
    }


def deck_from_row(row: UserCardDeck) -> DeckDefinition:
    return DeckDefinition(
        id=row.id,
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant or RulesVariant.STANDARD.value),
        cards=[DeckEntry.model_validate(e) for e in (row.cards or [])],
        style=row.image_style,
    )


async def refresh_catalog_art(db: AsyncSession, user: User, state: MatchState) -> None:
    latest = await build_user_card_catalog(db, user)
    for cid, card in state.card_catalog.items():
        fresh = latest.get(cid)
        if fresh is not None:
            card.image_url = fresh.image_url
            card.image_style = fresh.image_style


def sheet_voice(sheet: dict[str, Any]) -> Optional[str]:
    return str(sheet.get("voice") or "").strip() or None


def duel_summary(duel: CardDuel) -> dict[str, Any]:
    return {
        "id": duel.id,
        "status": duel.status,
        "variant": duel.variant,
        "player_character_id": duel.player_character_id,
        "player_name": duel.player_name,
        "player_portrait": duel.player_portrait,
        "player_deck_id": duel.player_deck_id,
        "player_deck_name": duel.player_deck_name,
        "opponent_character_id": duel.opponent_character_id,
        "opponent_name": duel.opponent_name,
        "opponent_portrait": duel.opponent_portrait,
        "opponent_deck_id": duel.opponent_deck_id,
        "opponent_deck_name": duel.opponent_deck_name,
        "opponent_skill": duel.opponent_skill,
        "opponent_style": duel.opponent_style,
        "turns_played": duel.turns_played,
        "created_at": duel.created_at.isoformat() if duel.created_at else None,
        "finished_at": duel.finished_at.isoformat() if duel.finished_at else None,
    }
