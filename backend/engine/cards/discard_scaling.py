"""Effects that are as strong as a discard pile is high."""

from __future__ import annotations

from backend.engine.cards.models import AbilityBlock, DiscardPile, DuelSide
from backend.engine.cards.state import MatchState

# What a duel has in one pile when such a card is usually played; for the point budget only.
TYPICAL_PILE = 4


def scaled_amount(state: MatchState, caster: DuelSide, ability: AbilityBlock) -> int:
    """The amount of ``ability`` right now: once per full set of discarded cards, if it scales."""
    scaling = ability.per_discard
    if scaling is None:
        return ability.amount
    side = caster if scaling.pile is DiscardPile.OWN else caster.other()
    return ability.amount * (len(state.players[side].discard) // scaling.cards)


def typical_factor(ability: AbilityBlock) -> float:
    return TYPICAL_PILE / ability.per_discard.cards if ability.per_discard else 1.0


def format_scaling(ability: AbilityBlock) -> str:
    """``for every 2 cards in your discard pile``, or nothing when the amount is fixed."""
    scaling = ability.per_discard
    if scaling is None:
        return ""
    cards = "card" if scaling.cards == 1 else f"{scaling.cards} cards"
    owner = "your" if scaling.pile is DiscardPile.OWN else "your opponent's"
    return f" for every {cards} in {owner} discard pile"
