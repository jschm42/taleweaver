"""Deck validation and distribution metrics for Talewyrd."""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.engine.cards.models import (
    MAX_COPIES_PER_CARD,
    MAX_DICE_BAG,
    MAX_EMBER,
    MAX_LEGENDARIES_PER_DECK,
    MIN_DICE_BAG,
    VARIANT_RULES,
    CardDefinition,
    DeckDefinition,
    Rarity,
)
from backend.engine.cards.rules_text import evaluate_card_budget


class DeckValidationResult(BaseModel):
    """Outcome of validating a deck against Talewyrd deck-building rules."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    total_cards: int = 0
    expected_cards: int = 30
    legendary_count: int = 0
    cost_curve: dict[int, int] = Field(default_factory=dict)
    kind_counts: dict[str, int] = Field(default_factory=dict)
    rarity_counts: dict[str, int] = Field(default_factory=dict)


def validate_deck(
    deck: DeckDefinition,
    catalog: dict[str, CardDefinition],
) -> DeckValidationResult:
    """Validate card counts, copy limits, legendary cap, and dice bag size."""
    expected_cards, _ = VARIANT_RULES[deck.variant]
    errors: list[str] = []
    warnings: list[str] = []
    cost_curve: dict[int, int] = {cost: 0 for cost in range(MAX_EMBER + 1)}
    kind_counts: dict[str, int] = {"FIGHTER": 0, "TRICK": 0, "SEAL": 0}
    rarity_counts: dict[str, int] = {r.value: 0 for r in Rarity}

    counts_by_id: dict[str, int] = {}
    for entry in deck.cards:
        counts_by_id[entry.card_id] = counts_by_id.get(entry.card_id, 0) + entry.count

    total_cards = 0
    legendary_count = 0
    for card_id, count in counts_by_id.items():
        card = catalog.get(card_id)
        if card is None:
            errors.append(f"Unknown card '{card_id}'.")
            continue
        total_cards += count
        if count > MAX_COPIES_PER_CARD:
            errors.append(
                f"'{card.name}' exceeds the limit of {MAX_COPIES_PER_CARD} copies ({count})."
            )
        if card.rarity is Rarity.LEGENDARY:
            legendary_count += count
        cost_curve[card.cost] = cost_curve.get(card.cost, 0) + count
        kind_counts[card.kind.value] = kind_counts.get(card.kind.value, 0) + count
        rarity_counts[card.rarity.value] = rarity_counts.get(card.rarity.value, 0) + count
        budget = evaluate_card_budget(card)
        if budget.over_budget:
            warnings.append(
                f"'{card.name}' is over its point budget ({budget.used} / {budget.budget})."
            )

    if total_cards != expected_cards:
        errors.append(
            f"Deck must contain exactly {expected_cards} cards for {deck.variant.value} mode "
            f"(currently {total_cards})."
        )
    if legendary_count > MAX_LEGENDARIES_PER_DECK:
        errors.append(
            f"Deck may contain at most {MAX_LEGENDARIES_PER_DECK} legendary card "
            f"(currently {legendary_count})."
        )
    if not (MIN_DICE_BAG <= len(deck.dice_bag) <= MAX_DICE_BAG):
        errors.append(
            f"Dice bag must contain between {MIN_DICE_BAG} and {MAX_DICE_BAG} dice "
            f"(currently {len(deck.dice_bag)})."
        )

    return DeckValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        total_cards=total_cards,
        expected_cards=expected_cards,
        legendary_count=legendary_count,
        cost_curve=cost_curve,
        kind_counts=kind_counts,
        rarity_counts=rarity_counts,
    )
