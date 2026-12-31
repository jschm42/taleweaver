"""The reaction roll: 2d6 plus attitude tells how an NPC takes something the author left open.

The dice belong to the NPC, not to the player: the player sees the reaction in the story and the
roll only in the system log. A reaction never starts a fight; an author who wants one lets the
NPC's attack rule read ``tw.npcs.get("ID").attitude``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from backend.engine.attitudes.core import clamp

MEETING = "meeting"
PROVOCATION = "provocation"
FAVOUR = "favour"
_KIND_MODIFIER = {MEETING: 0, PROVOCATION: -2, FAVOUR: 2}

_CHARMING, _AWKWARD = 14, 7

# From the lowest total: (total up to, reaction, change of the attitude, direction).
_TABLE: tuple[tuple[int, str, int, str], ...] = (
    (3, "openly hostile", -1, "is openly hostile: insults, threats or a refusal to talk"),
    (5, "dismissive", 0, "is dismissive: short answers, no help, wants to be left alone"),
    (8, "matter-of-fact", 0, "stays matter-of-fact: answers what is asked, no more"),
    (10, "forthcoming", 0, "is forthcoming: friendly, adds a useful remark on its own"),
    (99, "helpful", 1, "takes a liking to the protagonist and offers help on its own"),
)


@dataclass(frozen=True)
class Reaction:
    dice: tuple[int, int]
    modifier: int
    label: str
    change: int
    behaviour: str

    @property
    def total(self) -> int:
        return sum(self.dice) + self.modifier

    def as_dict(self) -> dict[str, Any]:
        return {"reaction": self.label, "total": self.total, "change": self.change}


def charisma_modifier(charisma: Any) -> int:
    """How the hero comes across at a first meeting."""
    value = charisma if isinstance(charisma, int) else 10
    return 1 if value >= _CHARMING else -1 if value <= _AWKWARD else 0


def roll_reaction(attitude: int, kind: str, extra: int = 0) -> Reaction:
    dice = (random.randint(1, 6), random.randint(1, 6))
    modifier = clamp(attitude) + _KIND_MODIFIER.get(kind, 0) + extra
    total = sum(dice) + modifier
    row = next(row for row in _TABLE if total <= row[0])
    return Reaction(dice, modifier, row[1], row[2], row[3])


def reaction_note(name: str, reaction: Reaction) -> str:
    """The system message; the client shows the ``[2d6]`` line in the system log only."""
    first, second = reaction.dice
    sign = "+" if reaction.modifier >= 0 else "-"
    roll = f"[2d6] {first} + {second} {sign} {abs(reaction.modifier)} = {reaction.total}"
    return f"**{name}** reacts: {reaction.label}.\n{roll}"


def reaction_direction(name: str, reaction: Reaction, reason: str = "") -> str:
    cause = f" to this: {reason}" if reason else ""
    return (
        f"{name} reacts{cause}. {name} {reaction.behaviour}. Show it in tone and gestures that "
        "fit the character. No attack, no new promises, secrets or items."
    )
