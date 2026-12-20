"""Thorns, Wall and fighters that grow with every sacrificed die."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_content import CardContent, card_from_content
from backend.engine.cards.card_generator import CardDraftSchema, normalize_card_draft
from backend.engine.cards.effects import damage_fighter
from backend.engine.cards.growth import add_keyword, is_growth
from backend.engine.cards.models import (
    AbilityBlock,
    AiSkill,
    AiStyle,
    DuelSide,
    RulesVariant,
)
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState, RolledDie

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _fighter(card_id: str, **fields) -> FighterInstance:
    values = {
        "uid": card_id.lower(),
        "card_id": card_id,
        "name": BASE_SET_CARDS[card_id].name,
        "path": 0,
        "might": 3,
        "endurance": 9,
        "max_endurance": 9,
        "played_on_round": 1,
    }
    return FighterInstance(**{**values, **fields})


def _board(
    mine: FighterInstance, rival: FighterInstance | None = None, dice: int = 0
) -> tuple[DuelRunner, MatchState]:
    """The player's third turn with empty hands and ``dice`` unused dice showing 1."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.card_catalog = dict(BASE_SET_CARDS)
    state.round_number = 3
    for side, fighter in ((ME, mine), (RIVAL, rival)):
        state.players[side].hand = []
        state.players[side].paths = [fighter, None, None]
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=1, resolved_value=1)
        for _ in range(dice)
    ]
    return runner, state


def _sacrifices(runner: DuelRunner, state: MatchState) -> list[DuelAction]:
    return [a for a in runner.legal_actions(state) if a.kind == "sacrifice_dice"]


def _end_turn(runner: DuelRunner, state: MatchState) -> MatchState:
    return runner.apply_action(state, DuelAction(kind="end_turn"))


def _growth(**fields) -> AbilityBlock:
    values = {"trigger": "ON_SACRIFICE", "effect": "MIGHT_MOD", "target": "SELF", "amount": 1}
    return AbilityBlock(**{**values, **fields})


def test_thorns_hurt_the_attacker_once_per_attack():
    runner, state = _board(
        _fighter("ASH_SCOUT"), _fighter("BRAMBLE_WARD", keywords=["THORNS:2"], might=0)
    )

    state = _end_turn(runner, state)

    attacker, target = state.players[ME].paths[0], state.players[RIVAL].paths[0]
    assert (attacker.endurance, target.endurance) == (7, 6)
    stung = [entry for entry in state.log if entry.meta.get("thorns")]
    assert [entry.text for entry in stung] == ["Ash Scout takes 2 damage from thorns."]


def test_thorns_work_when_their_fighter_falls_but_not_against_effects():
    runner, state = _board(
        _fighter("ASH_SCOUT", endurance=1),
        _fighter("BRAMBLE_WARD", keywords=["THORNS:1"], endurance=2),
    )
    damage_fighter(state, RIVAL, 0, 1)
    assert state.players[ME].paths[0].endurance == 1

    state = _end_turn(runner, state)

    assert state.players[ME].paths[0] is None
    assert state.players[RIVAL].paths[0] is None


@pytest.mark.parametrize(
    ("keywords", "blocking", "damage", "taken"),
    [
        (["WALL:2"], False, 5, 3),
        (["WALL:2"], False, 2, 1),
        (["WALL:9"], False, 5, 1),
        (["WALL:1", "TOUGH:2"], False, 5, 2),
        (["WALL:1", "TOUGH:2"], False, 2, 0),
        (["WALL:1"], True, 5, 2),
        (["WALL:1"], True, 2, 0),
    ],
)
def test_wall_holds_back_every_hit_but_lets_one_damage_through(keywords, blocking, damage, taken):
    _, state = _board(_fighter("MORTAR_GOLEM", keywords=keywords, blocking=blocking))

    damage_fighter(state, ME, 0, damage, is_attack=True)
    assert state.players[ME].paths[0].endurance == 9 - taken

    # Tough and the block are used up, the wall still stands.
    wall = int(keywords[0].split(":")[1])
    damage_fighter(state, ME, 0, damage, is_attack=True)
    assert state.players[ME].paths[0].endurance == 9 - taken - max(1, damage - wall)


@pytest.mark.parametrize(
    ("card_id", "keywords", "might_bonus"),
    [
        ("BRAMBLE_WARD", ["THORNS:3"], 0),
        ("MORTAR_GOLEM", ["WALL:3"], 0),
        ("PIP_EATER", [], 2),
    ],
)
def test_a_growing_fighter_takes_one_die_after_the_other(card_id, keywords, might_bonus):
    start = list(BASE_SET_CARDS[card_id].keywords)
    runner, state = _board(_fighter(card_id, keywords=start), dice=2)

    for left in (2, 1):
        offers = _sacrifices(runner, state)
        assert len(offers) == 1, left
        state = runner.apply_action(state, offers[0])
    assert _sacrifices(runner, state) == []

    fighter = state.players[ME].paths[0]
    assert (fighter.keywords, fighter.might_bonus) == (keywords, might_bonus)
    # The bonus stays; new dice make it grow further.
    state = _end_turn(runner, _end_turn(runner, state))
    assert state.players[ME].paths[0].might_bonus == might_bonus
    assert len(_sacrifices(runner, state)) == 1


def test_only_single_die_bonuses_of_the_fighter_itself_grow():
    assert is_growth(_growth())
    assert is_growth(_growth(effect="GRANT_KEYWORD", keyword="WALL:1"))
    for fields in (
        {"dice_cost": 2},
        {"target": "ALL_ALLY_FIGHTERS"},
        {"trigger": "ON_PLAY"},
        {"amount": -1},
        {"effect": "HEAL"},
        {"effect": "GRANT_KEYWORD", "keyword": "TOUGH:1"},
    ):
        assert not is_growth(_growth(**fields)), fields


def test_thorns_and_wall_add_up_while_other_keywords_stay_single():
    keywords = ["SWIFT", "WALL:1"]
    assert add_keyword(keywords, "WALL:2")
    assert add_keyword(keywords, "THORNS:1")
    assert not add_keyword(keywords, "SWIFT")
    assert keywords == ["SWIFT", "WALL:3", "THORNS:1"]


def test_growth_has_its_own_rules_text_and_budget():
    golem = BASE_SET_CARDS["MORTAR_GOLEM"]
    assert golem.rules_text == "Wall 1. Each sacrificed die: +1 Wall."
    assert BASE_SET_CARDS["PIP_EATER"].rules_text == "Each sacrificed die: +1 Might."
    # 1 might, 4 endurance, Wall 1 and its growth at 1.2 times the keyword.
    assert evaluate_card_budget(golem).used == 1.4 + 4 + 2.5 + 3.0


def test_own_and_generated_cards_keep_the_numbers():
    fields = {
        "name": "Hedge Knight",
        "kind": "FIGHTER",
        "cost": 3,
        "might": 1,
        "endurance": 4,
        "keywords": ["thorns:2", "WALL"],
        "abilities": [_growth(effect="GRANT_KEYWORD", keyword="THORNS:1").model_dump()],
    }
    own = card_from_content(CardContent(**fields), "own_1")
    drafted = normalize_card_draft(
        CardDraftSchema(**{**fields, "rarity": "COMMON", "flavor": "", "image_prompt": "A hedge"})
    )
    for card in (own, drafted):
        assert card.keywords == ["THORNS:2", "WALL:1"]
        assert is_growth(card.abilities[0])


def test_the_ai_does_not_throw_a_fighter_into_thorns():
    weak = _fighter("ASH_SCOUT", might=1, endurance=2)
    hedge = _fighter("BRAMBLE_WARD", keywords=["THORNS:2"], might=1)
    _, state = _board(weak, hedge)

    action = choose_action(state, AiSkill.ADEPT, AiStyle.CAUTIOUS)

    assert action.kind == "block"
