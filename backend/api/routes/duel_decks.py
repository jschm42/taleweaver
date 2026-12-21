"""The two decks of a new duel: found, checked and within the match format."""

from __future__ import annotations

import secrets
from typing import Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import deck_from_row, owned_deck
from backend.engine.cards.base_set import STARTER_DECKS
from backend.engine.cards.match_formats import (
    MatchFormat,
    PowerGapError,
    check_power_gap,
    random_starter,
)
from backend.engine.cards.models import CardDefinition, DeckDefinition, RulesVariant
from backend.engine.cards.validation import validate_deck
from backend.models.user import User
from backend.models.user_character import UserCharacter


class DuelDecksPayload(BaseModel):
    """The deck choices of a new duel."""

    player_deck_id: str = Field(min_length=1, max_length=64)
    opponent_deck_mode: Literal["deck", "starter", "random", "favorite"] = "random"
    opponent_deck_id: Optional[str] = Field(default=None, max_length=64)
    variant: RulesVariant = RulesVariant.QUICK
    match_format: MatchFormat = MatchFormat.OPEN


async def _deck_by_id(db: AsyncSession, deck_id: str, user: User) -> DeckDefinition:
    starter = STARTER_DECKS.get(deck_id)
    if starter is not None:
        return starter.model_copy(deep=True)
    return deck_from_row(await owned_deck(db, deck_id, user))


async def _chosen_opponent_deck(
    db: AsyncSession, payload: DuelDecksPayload, character: UserCharacter, user: User
) -> Optional[DeckDefinition]:
    """The deck the opponent was given, or None when a random starter is drawn."""
    if payload.opponent_deck_mode == "favorite" and character.favorite_deck_id:
        try:
            deck = await _deck_by_id(db, character.favorite_deck_id, user)
        except HTTPException:
            return None
        return deck if deck.variant is payload.variant else None
    if payload.opponent_deck_mode in ("deck", "starter") and payload.opponent_deck_id:
        return await _deck_by_id(db, payload.opponent_deck_id, user)
    return None


def _checked_power(
    deck: DeckDefinition, catalog: dict[str, CardDefinition], variant: RulesVariant, label: str
) -> int:
    """The deck's power; 400 when the deck cannot be played in ``variant``."""
    if deck.variant is not variant:
        raise HTTPException(
            status_code=400,
            detail=f"{label} '{deck.name}' is built for {deck.variant.value} mode, not {variant.value}.",
        )
    result = validate_deck(deck, catalog)
    if not result.valid:
        raise HTTPException(
            status_code=400,
            detail=f"{label} '{deck.name}' is invalid: {'; '.join(result.errors)}",
        )
    return result.power


async def resolve_duel_decks(
    db: AsyncSession,
    payload: DuelDecksPayload,
    character: UserCharacter,
    user: User,
    catalog: dict[str, CardDefinition],
) -> tuple[DeckDefinition, DeckDefinition]:
    """The player's and the opponent's deck; 400 when one is unplayable or they do not match."""
    own = await _deck_by_id(db, payload.player_deck_id, user)
    power = _checked_power(own, catalog, payload.variant, "Player deck")
    rival = await _chosen_opponent_deck(db, payload, character, user)
    try:
        if rival is None:
            seed = secrets.randbits(31)
            return own, random_starter(payload.variant, payload.match_format, power, catalog, seed)
        rival_power = _checked_power(rival, catalog, payload.variant, "Opponent deck")
        check_power_gap(payload.match_format, power, rival_power)
    except PowerGapError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return own, rival
