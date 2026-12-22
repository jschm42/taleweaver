"""Reactions: abilities that fire when a fighter survives damage or is healed."""

from __future__ import annotations

from backend.engine.cards.models import Trigger, TurnPhase
from backend.engine.cards.state import FighterInstance, MatchState


def take_reaction(
    state: MatchState, fighter: FighterInstance, trigger: Trigger, amount: int
) -> bool:
    """Whether ``fighter`` reacts now, and note that it did.

    Once per round and trigger, so that two fighters cannot keep each other going.
    """
    if amount <= 0 or state.phase is TurnPhase.FINISHED:
        return False
    if fighter.reaction_rounds.get(trigger.value) == state.round_number:
        return False
    card = state.card_catalog.get(fighter.card_id)
    if card is None or all(ability.trigger is not trigger for ability in card.abilities):
        return False
    fighter.reaction_rounds[trigger.value] = state.round_number
    return True
