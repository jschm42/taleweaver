"""Match formats: how far the deck power of both sides may lie apart."""

from __future__ import annotations

import random
from collections.abc import Mapping
from enum import StrEnum
from typing import Final, Optional

from pydantic import BaseModel

from backend.engine.cards.models import CardDefinition, DeckDefinition, RulesVariant
from backend.engine.cards.starter_decks import STARTER_DECKS
from backend.engine.cards.validation import deck_power


class MatchFormat(StrEnum):
    OPEN = "open"
    BALANCED = "balanced"


class MatchFormatInfo(BaseModel):
    """A format as the lobby offers it; without ``max_power_gap`` any two decks may meet."""

    id: MatchFormat
    name: str
    hint: str
    max_power_gap: Optional[int] = None


BALANCED_POWER_GAP = 10
MATCH_FORMATS: Final[list[MatchFormatInfo]] = [
    MatchFormatInfo(id=MatchFormat.OPEN, name="Open", hint="Any two decks may meet"),
    MatchFormatInfo(
        id=MatchFormat.BALANCED,
        name="Balanced",
        hint=f"Deck power at most {BALANCED_POWER_GAP} apart",
        max_power_gap=BALANCED_POWER_GAP,
    ),
]
_MAX_GAP: Final = {info.id: info.max_power_gap for info in MATCH_FORMATS}


class PowerGapError(ValueError):
    """The decks are too far apart for the chosen format."""


def _fits(match_format: MatchFormat, power: int, other: int) -> bool:
    max_gap = _MAX_GAP[match_format]
    return max_gap is None or abs(power - other) <= max_gap


def check_power_gap(match_format: MatchFormat, power: int, other: int) -> None:
    if not _fits(match_format, power, other):
        raise PowerGapError(
            f"These decks are too uneven for a {match_format.value} match: power {power} against "
            f"{other}, at most {_MAX_GAP[match_format]} apart."
        )


def random_starter(
    variant: RulesVariant,
    match_format: MatchFormat,
    power: int,
    catalog: Mapping[str, CardDefinition],
    seed: int,
) -> DeckDefinition:
    """A starter deck of ``variant`` that may meet a deck of ``power`` in ``match_format``."""
    fitting = [
        deck
        for deck in STARTER_DECKS.values()
        if deck.variant is variant and _fits(match_format, power, deck_power(deck, catalog))
    ]
    if not fitting:
        raise PowerGapError(
            f"No starter deck is close enough to your deck's power of {power} for a "
            f"{match_format.value} match."
        )
    return random.Random(seed).choice(fitting).model_copy(deep=True)
