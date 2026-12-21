"""How strong a card is for its price: 100 is the typical card of its kind.

The points of a card (``rules_text.evaluate_card_budget``) are set against the points its Ember
and dice allow. Fighters, tricks and seals turn that allowance to very different account, so each
kind has a par of its own. Mirrored in ``frontend/src/utils/cardPower.ts``,
explained in ``docs/specs/card_power.md``.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from backend.engine.cards.models import CardKind

# The share of its allowance a card of each kind uses at power 100. Fighters and tricks: about the
# middle of the base set. Seals: above it, because the base seals are weak for their price.
PAR_SHARE: Final[dict[CardKind, float]] = {
    CardKind.FIGHTER: 0.71,
    CardKind.TRICK: 0.47,
    CardKind.SEAL: 0.35,
}
WEAK_BELOW = 70
STRONG_ABOVE = 130
OVERPOWERED_ABOVE = 150


class PowerRating(StrEnum):
    WEAK = "WEAK"
    FAIR = "FAIR"
    STRONG = "STRONG"
    OVERPOWERED = "OVERPOWERED"


def card_power(kind: CardKind, used: float, budget: float) -> int:
    """The power of a card that uses ``used`` of ``budget`` points."""
    return max(0, int(100 * used / budget / PAR_SHARE[kind] + 0.5))


def power_rating(power: int) -> PowerRating:
    if power > OVERPOWERED_ABOVE:
        return PowerRating.OVERPOWERED
    if power > STRONG_ABOVE:
        return PowerRating.STRONG
    return PowerRating.WEAK if power < WEAK_BELOW else PowerRating.FAIR
