"""Dice conditions of abilities: a pair in the roll, or certain faces of the assigned die."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.models import AbilityBlock
from backend.engine.cards.state import RolledDie


def has_pair(dice: list[RolledDie]) -> bool:
    """Return True when two rolled dice resolve to the same numeric value."""
    values: set[int] = set()
    for die in dice:
        val = die.resolved_value if die.resolved_value is not None else die.raw_value
        if not isinstance(val, int):
            continue
        if val in values:
            return True
        values.add(val)
    return False


def die_matches_ability(
    ability: AbilityBlock,
    die: Optional[RolledDie],
    all_dice: list[RolledDie],
) -> bool:
    """Check whether an ability's die and pair conditions are satisfied."""
    if ability.pair and not has_pair(all_dice):
        return False
    if ability.die_min is None and ability.die_exact is None:
        return True
    if die is None:
        return False
    val = die.effective_value()
    if ability.die_exact is not None and val != ability.die_exact:
        return False
    return ability.die_min is None or val >= ability.die_min
