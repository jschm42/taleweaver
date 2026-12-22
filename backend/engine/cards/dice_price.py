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


def _sort_dice(indices: list[int], dice: list[RolledDie]) -> list[int]:
    return sorted(
        indices,
        key=lambda index: (
            dice[index].is_star,
            0 if dice[index].is_star else dice[index].effective_value(),
        ),
    )


def _matching_options(price: DicePrice, dice: list[RolledDie]) -> Optional[list[int]]:
    """Indices in a matching group of size ``price.count``; a valid cheapest group comes first."""
    unused = [index for index, die in enumerate(dice) if die.assigned_to is None]
    stars = _sort_dice([index for index in unused if dice[index].is_star], dice)
    by_value: dict[int, list[int]] = {}
    for index in unused:
        if not dice[index].is_star:
            by_value.setdefault(dice[index].effective_value(), []).append(index)
    first_group: Optional[list[int]] = None
    valid: set[int] = set()
    for value in sorted(by_value):
        group = by_value[value]
        fitting_stars = [index for index in stars if dice[index].sides >= value]
        if len(group) + len(fitting_stars) >= price.count:
            if first_group is None:
                first_group = (group + fitting_stars)[: price.count]
            valid.update(group)
            valid.update(fitting_stars)
    if len(stars) >= price.count:
        if first_group is None:
            first_group = stars[: price.count]
        valid.update(stars)
    if first_group is None:
        return None
    rest = _sort_dice([index for index in valid if index not in first_group], dice)
    return [*first_group, *rest]


def _chosen_match(chosen: list[int], dice: list[RolledDie]) -> bool:
    """True when the chosen unused dice can all show the same face (stars wild)."""
    if any(dice[index].assigned_to is not None for index in chosen):
        return False
    values = {dice[index].effective_value() for index in chosen if not dice[index].is_star}
    if not values:
        return True
    if len(values) > 1:
        return False
    face = next(iter(values))
    return all(not dice[index].is_star or dice[index].sides >= face for index in chosen)


def dice_for_price(price: DicePrice, dice: list[RolledDie]) -> Optional[list[int]]:
    """Every die that could pay, the least useful first; None when there are too few."""
    if price.matching:
        return _matching_options(price, dice)
    options = [index for index, die in enumerate(dice) if die_pays(price, die)]
    if len(options) < price.count:
        return None
    return _sort_dice(options, dice)


def pay_dice_price(
    pstate: PlayerMatchState, card: CardDefinition, chosen: list[int]
) -> dict[str, object]:
    """Spends the chosen dice; returns what the log entry of the card tells about them."""
    price = card.dice_price
    if price is None:
        return {}
    if len(chosen) != price.count or len(set(chosen)) != price.count:
        raise RuleViolationError(f"'{card.name}' needs {price.count} different dice.")
    if price.matching:
        if any(not (0 <= i < len(pstate.rolled_dice)) for i in chosen) or not _chosen_match(
            chosen, pstate.rolled_dice
        ):
            raise RuleViolationError(f"'{card.name}' needs {price.count} matching dice.")
    else:
        options = dice_for_price(price, pstate.rolled_dice) or []
        if not set(chosen) <= set(options):
            raise RuleViolationError(f"These dice do not pay for '{card.name}'.")
    for index in chosen:
        pstate.rolled_dice[index].assigned_to = f"price:{card.id}"
    return {"die_indices": list(chosen)}
