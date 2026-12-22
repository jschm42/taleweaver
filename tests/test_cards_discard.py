"""Abilities that are as strong as a discard pile is high."""

from __future__ import annotations

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_content import CardContent, card_from_content
from backend.engine.cards.card_generator import CardDraftSchema, normalize_card_draft
from backend.engine.cards.discard_scaling import scaled_amount
from backend.engine.cards.effects import execute_ability
from backend.engine.cards.growth import is_growth
from backend.engine.cards.models import AbilityBlock, DuelSide, RulesVariant
from backend.engine.cards.packages import content
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import FighterInstance, MatchState, public_match_view

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _state(own_pile: int = 0, enemy_pile: int = 0) -> tuple[DuelRunner, MatchState]:
    """The player's turn with empty hands, much Ember and one rival fighter on the first path."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.card_catalog = dict(BASE_SET_CARDS)
    for side, size in ((ME, own_pile), (RIVAL, enemy_pile)):
        state.players[side].hand = []
        state.players[side].discard = ["SPARK_BOLT"] * size
    state.players[ME].ember = 7
    state.players[RIVAL].paths[0] = FighterInstance(
        uid="rival",
        card_id="MORTAR_GOLEM",
        name="Golem",
        path=0,
        might=1,
        endurance=9,
        max_endurance=9,
        played_on_round=1,
    )
    return runner, state


def _block(**fields) -> AbilityBlock:
    values = {
        "trigger": "ON_PLAY",
        "effect": "DAMAGE",
        "target": "ENEMY_VITALITY",
        "amount": 1,
        "per_discard": {"pile": "OWN", "cards": 2},
    }
    return AbilityBlock(**{**values, **fields})


def _play(runner: DuelRunner, state: MatchState, card_id: str) -> MatchState:
    state.players[ME].hand = [card_id]
    action = next(a for a in runner.legal_actions(state) if a.kind == "play_card")
    return runner.apply_action(state, action)


@pytest.mark.parametrize(
    ("pile", "cards", "amount", "expected"),
    [("OWN", 1, 1, 5), ("OWN", 2, 1, 2), ("OWN", 2, 2, 4), ("ENEMY", 3, 1, 1), ("ENEMY", 5, 1, 0)],
)
def test_the_amount_counts_once_per_full_set_of_cards(pile, cards, amount, expected):
    _, state = _state(own_pile=5, enemy_pile=4)
    block = _block(amount=amount, per_discard={"pile": pile, "cards": cards})

    assert scaled_amount(state, ME, block) == expected


def test_each_side_counts_the_piles_from_its_own_view():
    _, state = _state(own_pile=6, enemy_pile=2)

    assert scaled_amount(state, ME, _block()) == 3
    assert scaled_amount(state, RIVAL, _block()) == 1


def test_a_trick_does_not_count_itself():
    runner, state = _state(own_pile=3)

    state = _play(runner, state, "LAST_RITES")

    assert state.players[RIVAL].paths[0].endurance == 6
    assert state.players[ME].discard[-1] == "LAST_RITES"


def test_a_fighter_keeps_the_might_it_entered_with():
    runner, state = _state(own_pile=4)

    state = _play(runner, state, "GRAVE_TENDER")
    tender = next(f for f in state.players[ME].paths if f)
    assert tender.might_bonus == 2

    state.players[ME].discard += ["SPARK_BOLT"] * 4
    assert tender.might_bonus == 2


def test_the_crow_feeds_on_the_rival_pile():
    runner, state = _state(own_pile=9, enemy_pile=7)
    before = state.players[RIVAL].vitality

    state = _play(runner, state, "CARRION_CROW")

    assert state.players[RIVAL].vitality == before - 2


def test_too_few_cards_do_nothing_and_say_so():
    _, state = _state(own_pile=1)
    before = state.players[RIVAL].vitality

    execute_ability(state, ME, _block())

    assert state.players[RIVAL].vitality == before
    assert state.log[-1].kind == "fizzle"


def test_only_effects_with_an_amount_can_scale():
    assert _block(effect="DRAW").per_discard is not None
    assert _block(effect="GRANT_KEYWORD", target="SELF", keyword="SWIFT").per_discard is None
    with pytest.raises(ValueError):
        _block(per_discard={"pile": "OWN", "cards": 6})


def test_a_scaled_sacrifice_is_no_growth():
    fields = {"trigger": "ON_SACRIFICE", "effect": "MIGHT_MOD", "target": "SELF"}

    assert is_growth(_block(**fields, per_discard=None))
    assert not is_growth(_block(**fields))


def test_rules_text_and_budget():
    assert (
        BASE_SET_CARDS["CARRION_CROW"].rules_text
        == "Swift. When played: deal 1 damage to enemy Vitality "
        "for every 3 cards in your opponent's discard pile."
    )
    rites = BASE_SET_CARDS["LAST_RITES"]
    fixed = rites.model_copy(deep=True)
    fixed.abilities[0].per_discard = None
    assert evaluate_card_budget(rites).used == 4 * evaluate_card_budget(fixed).used


def test_own_and_generated_cards_keep_the_scaling():
    fields = {
        "name": "Mourner",
        "kind": "FIGHTER",
        "cost": 3,
        "might": 1,
        "endurance": 4,
        "keywords": [],
        "abilities": [_block().model_dump()],
    }
    own = card_from_content(CardContent(**fields), "own_1")
    drafted = normalize_card_draft(
        CardDraftSchema(**{**fields, "rarity": "COMMON", "flavor": "", "image_prompt": "A mourner"})
    )
    for card in (own, drafted):
        assert card.abilities[0].per_discard == _block().per_discard


def test_cards_without_scaling_keep_their_hash(monkeypatch):
    """Installed cards of older packages must not look changed."""
    hashed = []
    monkeypatch.setattr(content, "_hash", lambda value: hashed.append(str(value)) or "")

    content.card_hash(BASE_SET_CARDS["SPARK_BOLT"], None)
    content.card_hash(BASE_SET_CARDS["LAST_RITES"], None)

    assert "per_discard" not in hashed[0]
    assert "per_discard" in hashed[1]


def test_both_piles_are_public():
    _, state = _state(own_pile=1)
    state.players[RIVAL].discard = ["MOTH_ECHO", "ASH_SCOUT"]

    view = public_match_view(state, ME)

    assert view["you"]["discard"] == ["SPARK_BOLT"]
    assert view["opponent"]["discard"] == ["MOTH_ECHO", "ASH_SCOUT"]
    assert view["opponent"]["discard_count"] == 2
