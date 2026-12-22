"""Destroying fighters and breaking enemy seals."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_content import CardContent, card_from_content
from backend.engine.cards.card_generator import CardDraftSchema, normalize_card_draft
from backend.engine.cards.card_lint import card_findings
from backend.engine.cards.effects import execute_ability
from backend.engine.cards.models import (
    AbilityBlock,
    AiSkill,
    AiStyle,
    CardDefinition,
    DuelSide,
    RulesVariant,
)
from backend.engine.cards.power import PowerRating
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState, SealInstance

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _state(hand: list[str], rival_seals: list[int | None]) -> tuple[DuelRunner, MatchState]:
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.card_catalog = dict(BASE_SET_CARDS)
    state.players[ME].hand = hand
    state.players[ME].ember = 7
    state.players[RIVAL].hand = []
    state.players[RIVAL].discard = []
    state.players[RIVAL].seals = [
        SealInstance(uid=f"r{i}", card_id="SEAL_OF_EMBERS", name=f"Rival {i}", remaining_turns=left)
        for i, left in enumerate(rival_seals)
    ]
    return runner, state


def _rival(state: MatchState, path: int = 0, **fields) -> FighterInstance:
    values = {
        "uid": f"rival{path}",
        "card_id": "MORTAR_GOLEM",
        "name": "Golem",
        "path": path,
        "might": 1,
        "endurance": 9,
        "max_endurance": 9,
        "played_on_round": 1,
    }
    fighter = FighterInstance(**{**values, **fields})
    state.players[RIVAL].paths[path] = fighter
    return fighter


def _plays(runner: DuelRunner, state: MatchState) -> list[DuelAction]:
    return [action for action in runner.legal_actions(state) if action.kind == "play_card"]


def _block(effect: str, target: str, trigger: str = "ON_PLAY", **fields) -> AbilityBlock:
    return AbilityBlock(trigger=trigger, effect=effect, target=target, amount=1, **fields)


def _kinds(state: MatchState) -> list[str]:
    return [entry.kind for entry in state.log]


def test_unmake_breaks_the_chosen_seal_without_firing_it_and_draws():
    runner, state = _state(["UNMAKE"], [2, None])
    plays = _plays(runner, state)
    assert [play.target_seal for play in plays] == ["r0", "r1"]
    after = runner.apply_action(state, plays[0])
    assert [seal.uid for seal in after.players[RIVAL].seals] == ["r1"]
    assert after.players[RIVAL].discard == ["SEAL_OF_EMBERS"]
    assert len(after.players[ME].hand) == 1
    entry = next(item for item in after.log if item.kind == "seal_break")
    assert entry.meta == {"side": "opponent", "uid": "r0", "name": "Rival 0"}


def test_cards_that_break_seals_can_be_played_without_one():
    runner, state = _state(["WAX_THIEF"], [])
    plays = _plays(runner, state)
    assert [(play.path, play.target_seal) for play in plays] == [(0, None), (1, None), (2, None)]
    after = runner.apply_action(state, plays[1])
    assert after.players[ME].paths[1] is not None
    assert "seal_break" not in _kinds(after)


def test_a_fighter_offers_every_path_with_every_seal():
    runner, state = _state(["WAX_THIEF"], [2, 3])
    assert len(_plays(runner, state)) == 6


def test_one_card_can_aim_at_a_seal_and_a_fighter():
    runner, state = _state(["BOTH"], [2, 3])
    blocks = [_block("BREAK_SEAL", "ENEMY_SEAL"), _block("DESTROY", "ENEMY_FIGHTER")]
    state.card_catalog["BOTH"] = CardDefinition(
        id="BOTH", name="Both", kind="TRICK", cost=1, abilities=blocks
    )
    _rival(state, 0)
    _rival(state, 2)
    plays = _plays(runner, state)
    assert {(play.target_seal, play.target_path) for play in plays} == {
        ("r0", 0),
        ("r0", 2),
        ("r1", 0),
        ("r1", 2),
    }


def test_nobody_choosing_breaks_the_seal_that_lasts_longest():
    _, state = _state([], [2, None, 3])
    execute_ability(state, ME, _block("BREAK_SEAL", "ENEMY_SEAL", "ON_ATTACK"))
    assert [seal.uid for seal in state.players[RIVAL].seals] == ["r0", "r2"]


def test_destroy_ignores_protection_and_is_no_damage():
    runner, state = _state(["LAST_TOLL"], [])
    state.players[ME].rolled_dice[0].resolved_value = None
    for die in state.players[ME].rolled_dice:
        die.raw_value, die.is_star = 5, False
    _rival(state, 0)
    _rival(state, 1, keywords=["TOUGH:3", "WALL:2"], blocking=True)
    play = next(item for item in _plays(runner, state) if item.target_path == 1)
    after = runner.apply_action(state, play)
    paths = after.players[RIVAL].paths
    assert (paths[0] is None, paths[1]) == (False, None)
    assert after.players[RIVAL].discard == ["MORTAR_GOLEM"]
    assert "destroy" in _kinds(after)
    assert "damage" not in _kinds(after)


def test_a_destroyed_fighter_still_falls_with_echo_and_its_last_effect():
    _, state = _state([], [])
    state.card_catalog["MARTYR"] = CardDefinition(
        id="MARTYR",
        name="Martyr",
        kind="FIGHTER",
        cost=1,
        endurance=1,
        abilities=[_block("DAMAGE", "ENEMY_VITALITY", "ON_FALL")],
    )
    _rival(state, 0, card_id="MARTYR", keywords=["ECHO"])
    before = state.players[ME].vitality
    execute_ability(state, ME, _block("DESTROY", "ENEMY_FIGHTER"), target_path=0)
    assert state.players[ME].vitality == before - 1
    assert state.players[RIVAL].hand == ["MARTYR"]


def test_the_ai_breaks_the_seal_that_lasts_longest():
    runner, state = _state(["UNMAKE"], [1, None, 2])
    state.players[ME].rolled_dice = []
    choice = choose_action(state, AiSkill.ADEPT, AiStyle.AGGRESSIVE, runner)
    assert (choice.kind, choice.target_seal) == ("play_card", "r1")


def test_breaking_always_aims_at_a_seal_and_the_text_says_so():
    block = _block("BREAK_SEAL", "ENEMY_FIGHTER")
    assert block.target.value == "ENEMY_SEAL"
    assert BASE_SET_CARDS["WAX_THIEF"].rules_text == "When played: break an enemy seal."
    assert BASE_SET_CARDS["LAST_TOLL"].rules_text == (
        "Costs 1 die of 5 or more. When played: destroy an enemy fighter."
    )


@pytest.mark.parametrize("card_id", ["WAX_THIEF", "UNMAKE", "LAST_TOLL"])
def test_the_base_cards_work_and_fit_their_budget(card_id):
    card = BASE_SET_CARDS[card_id]
    assert card_findings(card) == []
    assert evaluate_card_budget(card).rating is not PowerRating.OVERPOWERED


def test_destroying_all_fighters_at_once_is_reported_as_dead():
    card = CardDefinition(
        id="X", name="X", kind="TRICK", cost=7, abilities=[_block("DESTROY", "ALL_ENEMY_FIGHTERS")]
    )
    assert "does nothing" in card_findings(card)[0]


def test_own_and_generated_cards_keep_both_effects():
    blocks = [
        {"trigger": "ON_PLAY", "effect": "BREAK_SEAL", "target": "ENEMY_SEAL", "amount": 1},
        {"trigger": "ON_PLAY", "effect": "DESTROY", "target": "ENEMY_FIGHTER", "amount": 1},
    ]
    own = card_from_content(
        CardContent(name="Mine", kind="TRICK", cost=4, abilities=blocks), "MINE"
    )
    assert [ab.effect.value for ab in own.abilities] == ["BREAK_SEAL", "DESTROY"]
    draft = CardDraftSchema(
        name="Drawn",
        kind="TRICK",
        cost=4,
        rarity="RARE",
        flavor="f",
        image_prompt="p",
        abilities=blocks,
    )
    drawn = normalize_card_draft(draft)
    assert [ab.target.value for ab in drawn.abilities] == ["ENEMY_SEAL", "ENEMY_FIGHTER"]
