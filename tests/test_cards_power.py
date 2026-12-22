"""Card power, deck power and the match formats of Talewyrd."""

from __future__ import annotations

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.match_formats import (
    BALANCED_POWER_GAP,
    MatchFormat,
    PowerGapError,
    check_power_gap,
    random_starter,
)
from backend.engine.cards.models import CardDefinition, CardKind, RulesVariant
from backend.engine.cards.power import PowerRating
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.validation import deck_power, validate_deck


def _fighter(**fields) -> CardDefinition:
    values = {"id": "TEST", "name": "Test", "kind": CardKind.FIGHTER, "cost": 2, "might": 2}
    return CardDefinition(**{**values, **fields})


def test_power_grows_with_the_values_and_falls_with_the_price():
    base = evaluate_card_budget(_fighter(endurance=3))
    assert base.rating is PowerRating.FAIR
    assert evaluate_card_budget(_fighter(endurance=5)).power > base.power
    assert evaluate_card_budget(_fighter(endurance=3, cost=3)).power < base.power
    assert evaluate_card_budget(_fighter(endurance=12)).rating is PowerRating.OVERPOWERED
    assert evaluate_card_budget(_fighter(endurance=1, might=0)).rating is PowerRating.WEAK


@pytest.mark.parametrize("kind", [CardKind.FIGHTER, CardKind.TRICK])
def test_typical_base_cards_have_a_power_near_100(kind):
    powers = [evaluate_card_budget(c).power for c in BASE_SET_CARDS.values() if c.kind is kind]
    assert 90 <= sum(powers) / len(powers) <= 110


def test_deck_power_is_the_average_and_overpowered_cards_are_named():
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"].model_copy(deep=True)
    powers = [
        evaluate_card_budget(BASE_SET_CARDS[entry.card_id]).power
        for entry in deck.cards
        for _ in range(entry.count)
    ]
    assert deck_power(deck, BASE_SET_CARDS) == round(sum(powers) / len(powers))

    giant = _fighter(id=deck.cards[0].card_id, name="Giant", endurance=20)
    result = validate_deck(deck, {**BASE_SET_CARDS, giant.id: giant})
    assert result.power > deck_power(deck, BASE_SET_CARDS)
    assert "'Giant' is overpowered" in result.warnings[0]
    assert deck_power(deck, {}) == 0


def test_only_the_balanced_format_limits_the_gap():
    check_power_gap(MatchFormat.OPEN, 50, 200)
    check_power_gap(MatchFormat.BALANCED, 100, 100 + BALANCED_POWER_GAP)
    with pytest.raises(PowerGapError, match="power 100 against 111"):
        check_power_gap(MatchFormat.BALANCED, 100, 111)


def test_a_random_starter_fits_the_format():
    quick = RulesVariant.QUICK
    for seed in range(20):
        deck = random_starter(quick, MatchFormat.BALANCED, 88, BASE_SET_CARDS, seed)
        assert deck.variant is quick
        assert abs(deck_power(deck, BASE_SET_CARDS) - 88) <= BALANCED_POWER_GAP
    assert random_starter(quick, MatchFormat.OPEN, 300, BASE_SET_CARDS, 1).variant is quick
    with pytest.raises(PowerGapError, match="No starter deck"):
        random_starter(quick, MatchFormat.BALANCED, 300, BASE_SET_CARDS, 1)
