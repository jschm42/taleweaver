"""The check itself: d20 + attribute + bonuses against a fixed level, five possible grades.

Whoever asks for a check (Pass 1, a dialog option, a script) names an attribute and a level; the
number behind the level, the chance and the grade are decided here only. Combat keeps its own
rolls (``rules/skill_check.roll_attack``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

STATS: tuple[str, ...] = ("strength", "dexterity", "intelligence", "wisdom", "charisma")
LEVELS: dict[str, int] = {"easy": 16, "medium": 20, "hard": 24, "very_hard": 28}
DEFAULT_STAT = "dexterity"
DEFAULT_LEVEL = "medium"

BONUS_STEP = 2
MAX_BONUS = 6
# Missed by at most this much: the goal is reached, but it costs something.
NARROW_MARGIN = 3
DEFAULT_ATTRIBUTE = 10

CRITICAL = "critical"
SUCCESS = "success"
NARROW = "narrow"
FAILURE = "failure"
FUMBLE = "fumble"
SUCCESS_GRADES = frozenset({CRITICAL, SUCCESS, NARROW})

_DIE = range(1, 21)
_MAX_LABEL = 60


@dataclass(frozen=True)
class CheckBonus:
    """One circumstance that helps (+) or hinders (-)."""

    label: str
    value: int


@dataclass(frozen=True)
class CheckOdds:
    """What the player faces before the roll."""

    stat: str
    level: str
    attribute: int
    bonuses: tuple[CheckBonus, ...] = ()

    @property
    def target(self) -> int:
        return LEVELS[self.level]

    @property
    def bonus(self) -> int:
        return max(-MAX_BONUS, min(MAX_BONUS, sum(b.value for b in self.bonuses)))

    def grade(self, die: int) -> str:
        if die >= _DIE[-1]:
            return CRITICAL
        if die <= _DIE[0]:
            return FUMBLE
        missed_by = self.target - (die + self.attribute + self.bonus)
        if missed_by <= 0:
            return SUCCESS
        return NARROW if missed_by <= NARROW_MARGIN else FAILURE

    def _percent(self, grades: frozenset[str]) -> int:
        return sum(self.grade(die) in grades for die in _DIE) * 5

    @property
    def chance(self) -> int:
        """Chance of a full success in percent; a narrow one comes on top."""
        return self._percent(frozenset({CRITICAL, SUCCESS}))

    @property
    def narrow_chance(self) -> int:
        return self._percent(frozenset({NARROW}))

    def as_dict(self) -> dict[str, Any]:
        """The odds as sent to the client and handed to scripts."""
        return {
            "stat": self.stat,
            "difficulty": self.level,
            "target": self.target,
            "attribute": self.attribute,
            "bonus": self.bonus,
            "bonuses": [{"label": b.label, "value": b.value} for b in self.bonuses],
            "chance": self.chance,
            "narrow_chance": self.narrow_chance,
        }


@dataclass(frozen=True)
class CheckOutcome:
    """A rolled check. ``repeated``: nothing changed since it failed, so nothing was rolled."""

    odds: CheckOdds
    die: int
    reason: str = ""
    repeated: bool = False

    @property
    def grade(self) -> str:
        return FAILURE if self.repeated else self.odds.grade(self.die)

    @property
    def success(self) -> bool:
        return self.grade in SUCCESS_GRADES

    @property
    def total(self) -> int:
        return self.die + self.odds.attribute + self.odds.bonus

    def as_dict(self) -> dict[str, Any]:
        return {
            **self.odds.as_dict(),
            "roll": self.die,
            "total": self.total,
            "grade": self.grade,
            "success": self.success,
            "partial": self.grade == NARROW,
            "critical": self.grade == CRITICAL,
            "fumble": self.grade == FUMBLE,
            "reason": self.reason,
        }


def normalize_stat(raw: Any, default: str = DEFAULT_STAT) -> str:
    """The full attribute name; accepts the usual three-letter forms (``STR``, ``dex``)."""
    name = str(raw or "").strip().lower()
    if len(name) < 3:
        return default
    return next((stat for stat in STATS if stat.startswith(name)), default)


def normalize_level(raw: Any, default: str = DEFAULT_LEVEL) -> str:
    name = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    return name if name in LEVELS else default


def normalize_bonuses(raw: Any) -> tuple[CheckBonus, ...]:
    """``[{"label", "value"}]`` as bonuses; every single one is a step of +2 or -2."""
    bonuses: list[CheckBonus] = []
    for entry in raw if isinstance(raw, Iterable) and not isinstance(raw, (str, Mapping)) else ():
        if not isinstance(entry, Mapping):
            continue
        label = " ".join(str(entry.get("label") or "").split())[:_MAX_LABEL]
        hinders = str(entry.get("value", BONUS_STEP)).strip().startswith("-")
        if label:
            bonuses.append(CheckBonus(label, -BONUS_STEP if hinders else BONUS_STEP))
    return tuple(bonuses)


def odds_for(
    attributes: Mapping[str, Any], stat: Any, level: Any, bonuses: Iterable[CheckBonus] = ()
) -> CheckOdds:
    """The odds for a character with these effective attributes (equipment, status included)."""
    name = normalize_stat(stat)
    try:
        attribute = int(attributes.get(name) or 0) or DEFAULT_ATTRIBUTE
    except (TypeError, ValueError):
        attribute = DEFAULT_ATTRIBUTE
    return CheckOdds(name, normalize_level(level), attribute, tuple(bonuses))
