"""The log tells how much Ember a side has left, so the board can show it during a turn."""

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.models import TurnPhase
from backend.engine.cards.runner import DuelRunner


def test_every_card_is_paid_and_the_log_keeps_count():
    # Arrange
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    other = STARTER_DECKS["STARTER_STARBOUND_QUICK"]
    state = runner.start_match(deck, other, BASE_SET_CARDS, variant=deck.variant, seed=5)
    plays = 0

    # Act & Assert
    while state.phase is not TurnPhase.FINISHED and state.round_number < 12:
        side, before = state.active_side, state.players[state.active_side]
        action = choose_action(state, runner=runner)
        after = runner.apply_action(state, action)
        events = after.log[len(state.log) :]
        if action.kind == "play_card":
            card = BASE_SET_CARDS[before.hand[action.hand_index]]
            assert card.cost <= before.ember
            assert (events[0].meta["cost"], events[0].meta["ember"]) == (
                card.cost,
                before.ember - card.cost,
            )
            plays += 1
        counted = [e.meta["ember"] for e in events if "ember" in e.meta]
        if counted:
            assert counted[-1] == after.players[after.active_side].ember
        elif after.active_side is side:
            assert after.players[side].ember == before.ember
        state = after
    assert plays > 5
