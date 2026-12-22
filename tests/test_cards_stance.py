"""Fighters attack every turn without a die, or block the next hit instead."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.effects import damage_fighter
from backend.engine.cards.models import (
    BLOCK_REDUCTION,
    AiSkill,
    AiStyle,
    DuelSide,
    RulesVariant,
)
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState, RolledDie

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _fighter(uid: str, path: int = 0, **fields) -> FighterInstance:
    values = {
        "uid": uid,
        "card_id": "PEBBLE_GUARD",
        "name": uid,
        "path": path,
        "might": 3,
        "endurance": 9,
        "max_endurance": 9,
        "keywords": [],
        "played_on_round": 1,
    }
    return FighterInstance(**{**values, **fields})


def _board(
    mine: FighterInstance, rival: FighterInstance | None = None
) -> tuple[DuelRunner, MatchState]:
    """The player's third turn: ``mine`` against ``rival``, empty hands, one die showing 6."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.round_number = 3
    for side, fighter in ((ME, mine), (RIVAL, rival)):
        player = state.players[side]
        player.hand = []
        player.paths = [None, None, None]
        if fighter:
            player.paths[fighter.path] = fighter
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=6, resolved_value=6)
    ]
    return runner, state


def _stances(runner: DuelRunner, state: MatchState) -> list[tuple[str, int | None]]:
    return [
        (action.kind, action.path)
        for action in runner.legal_actions(state)
        if action.kind in ("block", "stop_block")
    ]


def _act(runner: DuelRunner, state: MatchState, kind: str, **fields) -> MatchState:
    return runner.apply_action(state, DuelAction(kind=kind, **fields))


@pytest.mark.parametrize(
    ("fields", "with_die", "damage"),
    [
        ({}, False, 3),
        ({}, True, 5),
        ({"might": 0}, False, 0),
        ({"keywords": ["SLUGGISH"]}, False, 0),
        ({"keywords": ["SLUGGISH"]}, True, 5),
        ({"played_on_round": 3}, False, 0),
        ({"played_on_round": 3, "keywords": ["SWIFT"]}, False, 3),
    ],
)
def test_ready_fighters_attack_with_or_without_a_die(fields, with_die, damage):
    runner, state = _board(_fighter("mine", **fields))
    before = state.players[RIVAL].vitality

    if with_die:
        state = _act(runner, state, "assign_die_attack", path=0, die_index=0)
    state = _act(runner, state, "end_turn")

    assert state.players[RIVAL].vitality == before - damage


def test_a_blocking_fighter_does_not_attack_and_can_change_its_mind():
    runner, state = _board(_fighter("mine"))
    before = state.players[RIVAL].vitality
    assert _stances(runner, state) == [("block", 0)]

    blocking = _act(runner, state, "block", path=0)
    assert _stances(runner, blocking) == [("stop_block", 0)]
    assert not [a for a in runner.legal_actions(blocking) if a.kind == "assign_die_attack"]
    assert _act(runner, blocking, "end_turn").players[RIVAL].vitality == before

    again = _act(runner, blocking, "stop_block", path=0)
    assert _act(runner, again, "end_turn").players[RIVAL].vitality == before - 3


def test_a_block_takes_the_edge_off_one_attack_and_ends_with_the_own_next_turn():
    runner, state = _board(_fighter("mine"), _fighter("rival", might=4))
    state = _act(runner, state, "block", path=0)
    state = _act(runner, state, "end_turn")
    assert state.players[ME].paths[0].blocking

    # An effect passes the block; only an attack uses it up.
    damage_fighter(state, ME, 0, 1)
    assert (state.players[ME].paths[0].endurance, state.players[ME].paths[0].blocking) == (8, True)
    damage_fighter(state, ME, 0, 4, is_attack=True)
    assert state.players[ME].paths[0].endurance == 8 - (4 - BLOCK_REDUCTION)
    assert state.log[-1].meta["blocked"] == BLOCK_REDUCTION
    damage_fighter(state, ME, 0, 4, is_attack=True)
    assert state.log[-1].meta["blocked"] == 0

    state.players[ME].paths[0].blocking = True
    state.players[RIVAL].paths[0] = None
    state = _act(runner, state, "end_turn")
    assert state.active_side is ME
    assert not state.players[ME].paths[0].blocking


def test_a_warden_blocks_for_the_empty_path_beside_it():
    runner, state = _board(_fighter("mine", path=1, keywords=["WARDEN"]), _fighter("rival"))
    vitality = state.players[ME].vitality
    state = _act(runner, state, "block", path=1)
    state = _act(runner, state, "end_turn")
    state.players[RIVAL].rolled_dice = []
    state = _act(runner, state, "end_turn")

    assert state.players[ME].vitality == vitality
    assert state.players[ME].paths[1].endurance == 9 - (3 - BLOCK_REDUCTION)


def test_a_fighter_may_block_in_the_round_it_was_played():
    runner, state = _board(_fighter("mine", played_on_round=3), _fighter("rival"))
    assert _stances(runner, state) == [("block", 0)]
    assert "assign_die_attack" not in {action.kind for action in runner.legal_actions(state)}

    state = _act(runner, _act(runner, state, "block", path=0), "end_turn")
    state.players[RIVAL].rolled_dice = []
    state = _act(runner, state, "end_turn")
    assert state.players[RIVAL].paths[0].endurance == 9 - 3  # only the strike back
    assert state.players[ME].paths[0].endurance == 9 - (3 - BLOCK_REDUCTION)


def test_fighters_that_hold_a_die_cannot_block():
    runner, armed = _board(_fighter("mine"))
    armed = _act(runner, armed, "assign_die_attack", path=0, die_index=0)
    assert _stances(runner, armed) == []
    for action in (DuelAction(kind="block", path=0), DuelAction(kind="stop_block", path=0)):
        with pytest.raises(RuleViolationError):
            runner.apply_action(armed, action)
    with pytest.raises(RuleViolationError):
        _act(runner, armed, "block", path=2)


def test_the_ai_blocks_when_that_saves_a_fighter():
    weak = _fighter("mine", might=0, endurance=4, keywords=["WARDEN"])
    runner, state = _board(weak, _fighter("rival", might=3))
    state.players[ME].rolled_dice = []

    action = choose_action(state, AiSkill.ADEPT, AiStyle.CAUTIOUS)

    assert (action.kind, action.path) == ("block", 0)
