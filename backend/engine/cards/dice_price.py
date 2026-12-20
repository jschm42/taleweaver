"""Cards that cost rolled dice on top of their Ember, some of them only with certain faces."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.models import CardDefinition, DicePrice
from backend.engine.cards.state import PlayerMatchState, RolledDie


def die_pays(price: DicePrice, die: RolledDie) -> bool:
    """Whether the unused die shows what the price asks for; a star counts as any of its values."""
    if die.assigned_to is not None:
        return False
    if price.die_exact is not None:
        return (
            price.die_exact <= die.sides
            if die.is_star
            else die.effective_value() == price.die_exact
        )
    if price.die_min is not None:
        return (die.sides if die.is_star else die.effective_value()) >= price.die_min
    return True


def dice_for_price(price: DicePrice, dice: list[RolledDie]) -> Optional[list[int]]:
    """Every die that could pay, the least useful first; None when there are too few."""
    options = [index for index, die in enumerate(dice) if die_pays(price, die)]
    if len(options) < price.count:
        return None
    return sorted(
        options,
        key=lambda index: (
            dice[index].is_star,
            0 if dice[index].is_star else dice[index].effective_value(),
        ),
    )


def pay_dice_price(
    pstate: PlayerMatchState, card: CardDefinition, chosen: list[int]
) -> dict[str, object]:
    """Spends the chosen dice; returns what the log entry of the card tells about them."""
    price = card.dice_price
    if price is None:
        return {}
    if len(chosen) != price.count or len(set(chosen)) != price.count:
        raise RuleViolationError(f"'{card.name}' needs {price.count} different dice.")
    options = dice_for_price(price, pstate.rolled_dice) or []
    if not set(chosen) <= set(options):
        raise RuleViolationError(f"These dice do not pay for '{card.name}'.")
    for index in chosen:
        pstate.rolled_dice[index].assigned_to = f"price:{card.id}"
    return {"die_indices": list(chosen)}
