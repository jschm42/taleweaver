"""The roll-off for the first turn."""

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.models import DuelSide
from backend.engine.cards.roll_off import Throw, roll_off
from backend.engine.cards.runner import DuelRunner


def test_only_ties_are_rolled_again():
    for throws in (roll_off() for _ in range(200)):
        assert all(throw.player == throw.opponent for throw in throws[:-1])
        assert throws[-1].player != throws[-1].opponent
        assert all(1 <= value <= 6 for throw in throws for value in throw)


@pytest.mark.parametrize(
    ("throws", "first"),
    [
        ([Throw(5, 2)], DuelSide.PLAYER),
        ([Throw(4, 4), Throw(1, 6)], DuelSide.OPPONENT),
    ],
)
def test_the_higher_roll_goes_first_and_the_log_shows_it(throws, first):
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = DuelRunner().start_match(
        deck, deck, BASE_SET_CARDS, variant=deck.variant, seed=1, throws=throws
    )

    assert (state.first_side, state.active_side) == (first, first)
    kinds = [entry.kind for entry in state.log]
    assert kinds[: len(throws) + 2] == ["roll_off"] * len(throws) + ["start", "turn_start"]
