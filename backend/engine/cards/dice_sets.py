"""The dice of a duel: both sides always roll the same bag, so the dice favor nobody."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from pydantic import BaseModel

from backend.engine.cards.models import (
    MAX_DICE_BAG,
    MIN_DICE_BAG,
    DieDefinition,
    standard_die,
)

DICE_PRESETS: Final[list[DieDefinition]] = [
    standard_die(6, "STD_D6"),
    DieDefinition(id="WEIGHTED_D6", name="Weighted d6", sides=6, faces=[2, 3, 4, 5, 6, 6]),
    DieDefinition(id="STAR_D6", name="Star d6", sides=6, faces=[1, 2, 3, 4, 5, "STAR"]),
    DieDefinition(id="SWIFT_D4", name="Swift d4", sides=4, faces=[1, 2, 3, "STAR"]),
    standard_die(8, "HEAVY_D8"),
    DieDefinition(
        id="FATE_D10", name="Fate d10", sides=10, faces=[1, 2, 3, 4, 5, 6, 7, 8, 9, "STAR"]
    ),
    standard_die(12, "TITAN_D12"),
]
_PRESETS_BY_ID: Final = {die.id: die for die in DICE_PRESETS}


class DiceSet(BaseModel):
    """A ready-made bag the lobby offers; ``dice`` holds preset ids."""

    id: str
    name: str
    dice: list[str]


DICE_SETS: Final[list[DiceSet]] = [
    # First = default. It holds a star, so cards that react to stars work in every duel.
    DiceSet(id="CLASSIC", name="Classic", dice=["STD_D6", "STD_D6", "STAR_D6"]),
    DiceSet(id="PLAIN", name="Plain", dice=["STD_D6", "STD_D6", "STD_D6"]),
    DiceSet(id="HEAVY", name="Heavy", dice=["STD_D6", "WEIGHTED_D6", "HEAVY_D8"]),
    DiceSet(id="FATE", name="Fate", dice=["SWIFT_D4", "STD_D6", "STAR_D6", "FATE_D10"]),
]
DEFAULT_DICE: Final[tuple[str, ...]] = tuple(DICE_SETS[0].dice)


def build_dice_bag(preset_ids: Sequence[str] = DEFAULT_DICE) -> list[DieDefinition]:
    """The dice for the given preset ids, each with an id of its own; ValueError when invalid."""
    if not MIN_DICE_BAG <= len(preset_ids) <= MAX_DICE_BAG:
        raise ValueError(f"Choose {MIN_DICE_BAG} to {MAX_DICE_BAG} dice for the duel.")
    unknown = sorted(set(preset_ids) - set(_PRESETS_BY_ID))
    if unknown:
        raise ValueError(f"Unknown dice: {', '.join(unknown)}.")
    return [
        _PRESETS_BY_ID[preset].model_copy(deep=True, update={"id": f"{preset}_{number}"})
        for number, preset in enumerate(preset_ids, start=1)
    ]
