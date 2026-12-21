"""How a character likes to play Talewyrd: a few traits that shift the weights of the AI."""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, Field

Weights = dict[str, float]

_TRAIT_RANGE: Final = 2
# What one step of a trait adds to a weight. Small on purpose: character, not handicap.
_TRAIT_SHIFTS: Final[dict[str, Weights]] = {
    "boldness": {"opp_vit": 0.15, "my_might": 0.08, "my_vit": -0.1},
    "loyalty": {"my_endurance": 0.15, "my_might": 0.05},
    "patience": {"hand": 0.15, "ember": 0.15, "seals": 0.2, "opp_vit": -0.05},
    "vengefulness": {"opp_might": 0.15, "opp_endurance": 0.15},
}


class Temperament(BaseModel):
    """Traits from -2 (the opposite) over 0 (ordinary) to 2 (very much so)."""

    boldness: int = Field(default=0, description="-2 timid to 2 reckless.")
    loyalty: int = Field(
        default=0, description="-2 throws its fighters away to 2 shields every one of them."
    )
    patience: int = Field(default=0, description="-2 acts at once to 2 prepares for long.")
    vengefulness: int = Field(
        default=0, description="-2 ignores enemy fighters to 2 hunts them down."
    )
    creed: str = Field(
        default="", description="One sentence, at most 20 words: how this character plays."
    )


def shift_weights(weights: Weights, temperament: Temperament) -> Weights:
    """``weights`` as a character with ``temperament`` sees them."""
    shifted = dict(weights)
    for trait, shifts in _TRAIT_SHIFTS.items():
        level = max(-_TRAIT_RANGE, min(_TRAIT_RANGE, getattr(temperament, trait)))
        for key, step in shifts.items():
            shifted[key] *= 1 + step * level
    return shifted
