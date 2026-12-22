"""Three seal slots per side: filling them, replacing a seal and counting seals down."""

from __future__ import annotations

from typing import Optional

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.models import MAX_SEALS, AiSkill, AiStyle, DuelSide, RulesVariant
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.seals import lasting_seals
from backend.engine.cards.state import DuelAction, MatchState, SealInstance

ME = DuelSide.PLAYER


def _seal_id() -> str:
    """A base seal that has no Ember or dice trouble and nothing to aim at."""
    return next(
        card.id
        for card in BASE_SET_CARDS.values()
        if card.kind.value == "SEAL"
        and not card.dice_price
        and all(ab.trigger.value != "ON_PLAY" for ab in card.abilities)
        and all("FIGHTER" not in ab.target.value for ab in card.abilities)
    )


def _state(turns: list[Optional[int]]) -> tuple[DuelRunner, MatchState]:
    """The player's turn with one seal in hand and a seal per entry of ``turns`` in play."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.card_catalog = dict(BASE_SET_CARDS)
    me = state.players[ME]
    me.hand = [_seal_id()]
    me.discard = []
    me.ember = 7
    me.seals = [
        SealInstance(uid=f"old{i}", card_id="SEAL_OF_EMBERS", name=f"Old {i}", remaining_turns=left)
        for i, left in enumerate(turns)
    ]
    return runner, state


def _plays(runner: DuelRunner, state: MatchState) -> list[DuelAction]:
    return [action for action in runner.legal_actions(state) if action.kind == "play_card"]


def test_a_free_slot_takes_the_seal_without_a_choice():
    runner, state = _state([3, 3])
    plays = _plays(runner, state)
    assert [play.replace_uid for play in plays] == [None]
    after = runner.apply_action(state, plays[0]).players[ME]
    assert [seal.uid for seal in after.seals][:2] == ["old0", "old1"]
    assert len(after.seals) == MAX_SEALS
    assert after.discard == []


def test_full_slots_offer_every_seal_for_replacement():
    runner, state = _state([3, 3, None])
    assert [play.replace_uid for play in _plays(runner, state)] == ["old0", "old1", "old2"]


def test_the_new_seal_takes_the_slot_and_the_old_one_is_discarded_silently():
    runner, state = _state([3, 3, None])
    vitality = state.players[ME].vitality
    after = runner.apply_action(state, _plays(runner, state)[1])
    me = after.players[ME]
    assert [seal.card_id for seal in me.seals] == ["SEAL_OF_EMBERS", _seal_id(), "SEAL_OF_EMBERS"]
    assert me.discard == ["SEAL_OF_EMBERS"]
    assert me.vitality == vitality
    entry = next(item for item in after.log if item.kind == "seal_replace")
    assert entry.meta == {"side": "player", "uid": "old1", "name": "Old 1"}


@pytest.mark.parametrize(
    ("turns", "replace"), [([3, 3, 3], None), ([3, 3, 3], "gone"), ([3], "old0")]
)
def test_wrong_replacements_are_refused_and_change_nothing(turns, replace):
    runner, state = _state(turns)
    before = state.model_dump()
    with pytest.raises(RuleViolationError):
        runner.apply_action(state, DuelAction(kind="play_card", hand_index=0, replace_uid=replace))
    assert state.model_dump() == before


def test_a_running_duel_with_more_seals_keeps_them_but_gets_no_further_one():
    runner, state = _state([3, 3, 3, 3])
    plays = _plays(runner, state)
    assert len(plays) == 4
    assert len(runner.apply_action(state, plays[0]).players[ME].seals) == 4


def test_the_ai_replaces_only_a_seal_that_ends_this_turn():
    runner, state = _state([4, 1, None])
    assert lasting_seals(state, ME) == 2
    state.players[ME].rolled_dice = []
    choice = choose_action(state, AiSkill.ADEPT, AiStyle.PLAYFUL, runner)
    assert (choice.kind, choice.replace_uid) == ("play_card", "old1")
    _, lasting = _state([4, 3, None])
    lasting.players[ME].rolled_dice = []
    assert choose_action(lasting, AiSkill.ADEPT, AiStyle.PLAYFUL, runner).kind != "play_card"
