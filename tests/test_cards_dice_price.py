"""Cards that cost rolled dice, and moves that aim at a chosen fighter."""

from __future__ import annotations

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_content import CardContent, card_from_content
from backend.engine.cards.card_generator import CardDraftSchema, normalize_card_draft
from backend.engine.cards.models import (
    AbilityBlock,
    CardDefinition,
    CardKind,
    DicePrice,
    DuelSide,
    EffectType,
    Rarity,
    RulesVariant,
    TargetType,
    Trigger,
)
from backend.engine.cards.packages.content import card_hash
from backend.engine.cards.rules_text import evaluate_card_budget, render_rules_text
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState, RolledDie


def _die(value: int | str, sides: int = 6) -> RolledDie:
    star = value == "STAR"
    return RolledDie(
        die_id="d",
        name="die",
        sides=sides,
        raw_value=value,
        is_star=star,
        resolved_value=None if star else value,
    )


def _fighter(uid: str, path: int, card_id: str = "PEBBLE_GUARD") -> FighterInstance:
    return FighterInstance(
        uid=uid,
        card_id=card_id,
        name=uid,
        path=path,
        might=2,
        endurance=9,
        max_endurance=9,
        keywords=[],
        played_on_round=1,
    )


def _board(card: CardDefinition, *dice: int | str) -> tuple[DuelRunner, MatchState]:
    """The player's turn with ``card`` alone in hand, plenty of Ember and an empty board."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5)
    state.card_catalog[card.id] = card
    state.active_side = DuelSide.PLAYER
    state.round_number = 3
    player = state.players[DuelSide.PLAYER]
    player.hand = [card.id]
    player.ember = 7
    player.paths = [None, None, None]
    player.rolled_dice = [_die(value) for value in dice]
    state.players[DuelSide.OPPONENT].paths = [None, None, None]
    return runner, state


def _card(**fields) -> CardDefinition:
    return CardDefinition(
        **{
            "id": "TEST_CARD",
            "name": "Test card",
            "kind": CardKind.TRICK,
            "cost": 1,
            "rarity": Rarity.COMMON,
            "abilities": [_ability(EffectType.DAMAGE, TargetType.ENEMY_VITALITY)],
            **fields,
        }
    )


def _ability(effect: EffectType, target: TargetType, trigger=Trigger.ON_PLAY, **fields):
    return AbilityBlock(trigger=trigger, effect=effect, target=target, amount=2, **fields)


def _plays(runner: DuelRunner, state: MatchState) -> list[DuelAction]:
    return [action for action in runner.legal_actions(state) if action.kind == "play_card"]


@pytest.mark.parametrize(
    ("price", "dice", "chosen", "options"),
    [
        ({"count": 1}, (5, 2, 4), [1], [1, 2, 0]),
        ({"count": 2, "die_exact": 6}, (6, 1, 6), [0, 2], [0, 2]),
        ({"count": 2, "die_min": 5}, ("STAR", 5, 6), [1, 2], [1, 2, 0]),
        ({"count": 1, "die_exact": 1}, ("STAR", 4, 4), [0], [0]),
    ],
)
def test_a_price_offers_the_dice_that_pay_and_picks_the_weakest(price, dice, chosen, options):
    # Arrange
    runner, state = _board(_card(dice_price=DicePrice(**price)), *dice)

    # Act
    (move,) = _plays(runner, state)
    after = runner.apply_action(state, move).players[DuelSide.PLAYER]

    # Assert
    assert (move.dice, move.dice_options) == (chosen, options)
    spent = [index for index, die in enumerate(after.rolled_dice) if die.assigned_to]
    assert spent == sorted(chosen)
    assert after.ember == 6


@pytest.mark.parametrize("dice", [(6, 1, 5), (4, 4, 4), ()])
def test_without_the_right_dice_the_card_cannot_be_played(dice):
    runner, state = _board(_card(dice_price=DicePrice(count=2, die_exact=6)), *dice)

    assert _plays(runner, state) == []


@pytest.mark.parametrize("dice", [[], [0], [0, 0], [0, 1], [0, 2, 3], [0, 9]])
def test_a_price_is_not_paid_with_other_dice(dice):
    # Arrange
    runner, state = _board(_card(dice_price=DicePrice(count=2, die_exact=6)), 6, 1, 6, 6)

    # Act & Assert
    with pytest.raises(RuleViolationError):
        runner.apply_action(state, DuelAction(kind="play_card", hand_index=0, dice=dice))


def test_the_log_names_the_dice_a_card_cost():
    runner, state = _board(_card(dice_price=DicePrice(count=2)), 3, 1, 6)

    after = runner.apply_action(state, DuelAction(kind="play_card", hand_index=0, dice=[2, 0]))

    event = next(entry for entry in after.log if entry.kind == "play")
    assert event.meta["die_indices"] == [2, 0]


def test_rules_text_and_budget_tell_the_price():
    # Arrange
    plain = _card()
    rare = _card(dice_price=DicePrice(count=1, die_exact=6))

    # Act & Assert
    assert render_rules_text(rare).startswith("Costs 1 die showing 6. ")
    assert "Costs 2 dice of 4 or more." in render_rules_text(
        _card(dice_price=DicePrice(count=2, die_min=4))
    )
    assert evaluate_card_budget(plain).budget == 6.0
    assert evaluate_card_budget(_card(dice_price=DicePrice(count=2))).budget == 10.0
    assert evaluate_card_budget(rare).budget == 10.08


def test_an_exact_face_replaces_the_minimum():
    price = DicePrice(count=1, die_min=3, die_exact=6)

    assert price.die_min is None


def test_the_price_survives_authoring_and_counts_for_the_hash():
    # Arrange
    content = CardContent(
        name="Toll", kind=CardKind.TRICK, cost=0, dice_price=DicePrice(count=2, die_min=5)
    )

    # Act
    card = card_from_content(content, card_id="TOLL")

    # Assert
    assert card.dice_price == DicePrice(count=2, die_min=5)
    assert card_hash(card, None) != card_hash(card.model_copy(update={"dice_price": None}), None)


def test_a_generated_card_keeps_a_usable_price():
    # Arrange
    draft = CardDraftSchema.model_validate(
        {
            "name": "Omen",
            "kind": "TRICK",
            "cost": 0,
            "rarity": "RARE",
            "dice_price": {"count": 9, "die_exact": 6},
        }
    )

    # Act
    card = normalize_card_draft(draft)

    # Assert
    assert card.dice_price is not None
    assert (card.dice_price.count, card.dice_price.die_exact) == (3, 6)


def test_a_trick_hits_the_fighter_the_player_chose():
    # Arrange
    card = _card(abilities=[_ability(EffectType.DAMAGE, TargetType.ENEMY_FIGHTER)])
    runner, state = _board(card)
    enemies = state.players[DuelSide.OPPONENT]
    enemies.paths = [_fighter("a", 0), None, _fighter("c", 2)]

    # Act
    moves = _plays(runner, state)
    after = runner.apply_action(state, moves[1]).players[DuelSide.OPPONENT]

    # Assert
    assert [(m.target_side, m.target_path) for m in moves] == [
        (DuelSide.OPPONENT, 0),
        (DuelSide.OPPONENT, 2),
    ]
    assert [f.endurance for f in after.paths if f] == [9, 7]


def test_a_fighter_played_may_choose_itself_as_the_ally():
    # Arrange
    card = _card(
        kind=CardKind.FIGHTER,
        might=1,
        endurance=3,
        abilities=[_ability(EffectType.MIGHT_MOD, TargetType.ALLY_FIGHTER)],
    )
    runner, state = _board(card)
    state.players[DuelSide.PLAYER].paths = [_fighter("a", 0), None, None]

    # Act
    moves = [move for move in _plays(runner, state) if move.path == 1]
    after = runner.apply_action(state, moves[1]).players[DuelSide.PLAYER]

    # Assert
    assert [move.target_path for move in moves] == [0, 1]
    assert [f.might_bonus for f in after.paths if f] == [0, 2]


@pytest.mark.parametrize(
    ("trigger", "fields", "kind"),
    [
        (Trigger.ON_SACRIFICE, {"dice_cost": 1}, "sacrifice_dice"),
        (Trigger.ON_DIE_ASSIGNED, {"die_min": 3}, "assign_die_ability"),
    ],
)
def test_fighter_abilities_hit_the_chosen_enemy(trigger, fields, kind):
    # Arrange
    ability = _ability(EffectType.DAMAGE, TargetType.ENEMY_FIGHTER, trigger, **fields)
    card = _card(kind=CardKind.FIGHTER, might=1, endurance=5, abilities=[ability])
    runner, state = _board(card, 4)
    state.players[DuelSide.PLAYER].hand = []
    state.players[DuelSide.PLAYER].paths = [_fighter("own", 0, card.id), None, None]
    state.players[DuelSide.OPPONENT].paths = [_fighter("a", 0), _fighter("b", 1), None]

    # Act
    moves = [action for action in runner.legal_actions(state) if action.kind == kind]
    after = runner.apply_action(state, moves[-1]).players[DuelSide.OPPONENT]

    # Assert
    assert [move.target_path for move in moves] == [0, 1]
    assert [f.endurance for f in after.paths if f] == [9, 7]


def test_every_base_card_with_a_price_shows_it():
    priced = [card for card in BASE_SET_CARDS.values() if card.dice_price]

    assert len(priced) == 15
    assert all(card.rules_text.startswith("Costs ") for card in priced)


def test_matching_dice_price_accepts_any_pair_or_triple_with_wild_stars():
    pair_card = _card(dice_price=DicePrice(count=2, matching=True))
    assert render_rules_text(pair_card).startswith("Costs 2 matching dice.")

    # Non-matching roll cannot pay
    runner, state = _board(pair_card, 1, 3, 5)
    assert _plays(runner, state) == []

    # Matching pair works even when not 1s
    runner, state = _board(pair_card, 2, 5, 2)
    plays = _plays(runner, state)
    assert len(plays) == 1
    assert sorted(plays[0].dice) == [0, 2]
    with pytest.raises(RuleViolationError):
        runner.apply_action(state, plays[0].model_copy(update={"dice": [0, 1]}))
    after = runner.apply_action(state, plays[0])
    assert after.players[DuelSide.PLAYER].rolled_dice[0].assigned_to == "price:TEST_CARD"
    assert after.players[DuelSide.PLAYER].rolled_dice[2].assigned_to == "price:TEST_CARD"

    # Star pairs with the lowest non-star die in initial choice
    runner, state = _board(pair_card, 2, 4, "STAR")
    plays = _plays(runner, state)
    assert len(plays) == 1
    assert plays[0].dice == [0, 2]
    assert set(plays[0].dice_options) == {0, 1, 2}

    # Triple matching works with two equal dice plus a star
    triple_card = _card(dice_price=DicePrice(count=3, matching=True))
    assert render_rules_text(triple_card).startswith("Costs 3 matching dice.")
    runner, state = _board(triple_card, 4, 4, "STAR")
    plays = _plays(runner, state)
    assert len(plays) == 1
    assert sorted(plays[0].dice) == [0, 1, 2]

    # count=1 clears matching
    assert DicePrice(count=1, matching=True).matching is False
