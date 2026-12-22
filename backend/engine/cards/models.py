"""Data models, enums, and constants for the Talewyrd card and dice game."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.core.content_credits import LICENSE_URL_PATTERN

MAX_EMBER = 7
# How many dice a side may trade for 1 Ember each per turn.
MAX_EMBER_TRADES = 1
HAND_LIMIT = 7
NUM_PATHS = 3
MAX_SEALS = 3
# The side that goes second gets this in its first turn, because striking first is an advantage.
SECOND_SIDE_EMBER = 1
MIN_DICE_BAG = 3
MAX_DICE_BAG = 5
MAX_SACRIFICE_DICE = 3
OPENING_HAND_SIZE = 3
EMPTY_DECK_PENALTY = 2
MAX_COPIES_PER_CARD = 2
MAX_LEGENDARIES_PER_DECK = 1
ALLOWED_DIE_SIDES = (4, 6, 8, 10, 12)


class CardKind(StrEnum):
    FIGHTER = "FIGHTER"
    TRICK = "TRICK"
    SEAL = "SEAL"


class Rarity(StrEnum):
    COMMON = "COMMON"
    UNCOMMON = "UNCOMMON"
    RARE = "RARE"
    LEGENDARY = "LEGENDARY"


class Keyword(StrEnum):
    SWIFT = "SWIFT"
    WARDEN = "WARDEN"
    BREAKTHROUGH = "BREAKTHROUGH"
    TOUGH = "TOUGH"
    LUCKY = "LUCKY"
    ECHO = "ECHO"
    SPARK = "SPARK"
    TWIN = "TWIN"
    SLUGGISH = "SLUGGISH"
    THORNS = "THORNS"
    WALL = "WALL"
    RANGED = "RANGED"
    SOARING = "SOARING"
    SKYWATCH = "SKYWATCH"


# These carry a number, e.g. ``TOUGH:2``.
VALUED_KEYWORDS = {Keyword.TOUGH, Keyword.SPARK, Keyword.THORNS, Keyword.WALL}
# Granting one of these again adds to its number.
GROWING_KEYWORDS = {Keyword.THORNS, Keyword.WALL}


class Trigger(StrEnum):
    ON_PLAY = "ON_PLAY"
    ON_DIE_ASSIGNED = "ON_DIE_ASSIGNED"
    ON_ATTACK = "ON_ATTACK"
    ON_FALL = "ON_FALL"
    ON_DAMAGED = "ON_DAMAGED"
    ON_HEALED = "ON_HEALED"
    ON_TURN_START = "ON_TURN_START"
    ON_TURN_END = "ON_TURN_END"
    ON_STAR_ROLLED = "ON_STAR_ROLLED"
    ON_SACRIFICE = "ON_SACRIFICE"


class EffectType(StrEnum):
    DAMAGE = "DAMAGE"
    HEAL = "HEAL"
    DRAW = "DRAW"
    EMBER = "EMBER"
    REROLL = "REROLL"
    DIE_MOD = "DIE_MOD"
    MIGHT_MOD = "MIGHT_MOD"
    GRANT_KEYWORD = "GRANT_KEYWORD"
    RETURN_TO_HAND = "RETURN_TO_HAND"
    DESTROY = "DESTROY"
    BREAK_SEAL = "BREAK_SEAL"


class TargetType(StrEnum):
    SELF = "SELF"
    SELF_VITALITY = "SELF_VITALITY"
    ENEMY_VITALITY = "ENEMY_VITALITY"
    OPPOSITE_FIGHTER = "OPPOSITE_FIGHTER"
    ENEMY_FIGHTER = "ENEMY_FIGHTER"
    ALLY_FIGHTER = "ALLY_FIGHTER"
    ALL_ENEMY_FIGHTERS = "ALL_ENEMY_FIGHTERS"
    ALL_ALLY_FIGHTERS = "ALL_ALLY_FIGHTERS"
    RANDOM_ENEMY_FIGHTER = "RANDOM_ENEMY_FIGHTER"
    ASSIGNED_DIE = "ASSIGNED_DIE"
    ENEMY_SEAL = "ENEMY_SEAL"


class DiscardPile(StrEnum):
    OWN = "OWN"
    ENEMY = "ENEMY"


# Only the amount of these effects can depend on a discard pile.
SCALABLE_EFFECTS = {
    EffectType.DAMAGE,
    EffectType.HEAL,
    EffectType.DRAW,
    EffectType.EMBER,
    EffectType.MIGHT_MOD,
}
MAX_DISCARD_STEP = 5


class RulesVariant(StrEnum):
    STANDARD = "standard"
    QUICK = "quick"


class AiSkill(StrEnum):
    NOVICE = "novice"
    ADEPT = "adept"
    MASTER = "master"


class AiStyle(StrEnum):
    CAUTIOUS = "cautious"
    AGGRESSIVE = "aggressive"
    PLAYFUL = "playful"


class DuelSide(StrEnum):
    PLAYER = "player"
    OPPONENT = "opponent"

    def other(self) -> DuelSide:
        return DuelSide.OPPONENT if self is DuelSide.PLAYER else DuelSide.PLAYER


class TurnPhase(StrEnum):
    MAIN = "main"
    FINISHED = "finished"


VARIANT_RULES: dict[RulesVariant, tuple[int, int]] = {
    RulesVariant.STANDARD: (30, 20),
    RulesVariant.QUICK: (15, 12),
}
# Extra opening cards of the side that goes second; the first strike weighs more in short duels.
SECOND_SIDE_CARDS: dict[RulesVariant, int] = {
    RulesVariant.STANDARD: 2,
    RulesVariant.QUICK: 2,
}

# How much a blocking fighter takes off the next attack that hits it.
BLOCK_REDUCTION = 2

DieFace = int | Literal["STAR"]
# New duels use six-sided dice only; saved duels may still hold the others.
DieSides = Literal[4, 6, 8, 10, 12]
# The highest face a die condition can ask for and still be met.
HIGHEST_FACE = 6


def _default_d6_faces() -> list[DieFace]:
    return [1, 2, 3, 4, 5, 6]


class DieDefinition(BaseModel):
    """A playable die in a player's dice bag, optionally with custom faces or star jokers."""

    id: str
    name: str
    sides: DieSides = 6
    faces: list[DieFace] = Field(default_factory=_default_d6_faces)

    @model_validator(mode="after")
    def _check_faces(self) -> DieDefinition:
        if len(self.faces) != self.sides:
            raise ValueError(f"Die '{self.name}' must have exactly {self.sides} faces.")
        for face in self.faces:
            if face == "STAR":
                continue
            if not isinstance(face, int) or face < 1 or face > self.sides:
                raise ValueError(
                    f"Die '{self.name}' face {face!r} must be between 1 and {self.sides} or 'STAR'."
                )
        return self


def standard_die(sides: DieSides = 6, die_id: Optional[str] = None) -> DieDefinition:
    """Return a standard fair die with faces 1..sides."""
    return DieDefinition(
        id=die_id or f"STD_D{sides}",
        name=f"Standard d{sides}",
        sides=sides,
        faces=list(range(1, sides + 1)),
    )


class DiscardScaling(BaseModel):
    """The amount counts once for every ``cards`` cards in one of the discard piles."""

    pile: DiscardPile = DiscardPile.OWN
    cards: int = Field(default=1, ge=1, le=MAX_DISCARD_STEP)


class AbilityBlock(BaseModel):
    """A fixed, data-driven effect building block attached to a card."""

    trigger: Trigger
    effect: EffectType
    target: TargetType
    amount: int = 0
    keyword: Optional[str] = None
    die_min: Optional[int] = Field(default=None, ge=1, le=12)
    die_exact: Optional[int] = Field(default=None, ge=1, le=12)
    pair: bool = False
    # ON_SACRIFICE only: how many rolled dice the fighter's owner gives up for the effect.
    dice_cost: Optional[int] = Field(default=None, ge=1, le=MAX_SACRIFICE_DICE)
    per_discard: Optional[DiscardScaling] = None

    @model_validator(mode="after")
    def _check_seal_target(self) -> AbilityBlock:
        # Breaking has one kind of target, so a generated or imported card cannot get it wrong.
        if self.effect is EffectType.BREAK_SEAL:
            self.target = TargetType.ENEMY_SEAL
        return self

    @model_validator(mode="after")
    def _check_scaling(self) -> AbilityBlock:
        if self.effect not in SCALABLE_EFFECTS:
            self.per_discard = None
        return self

    @model_validator(mode="after")
    def _check_dice_cost(self) -> AbilityBlock:
        if self.trigger is not Trigger.ON_SACRIFICE:
            self.dice_cost = None
            return self
        self.dice_cost = self.dice_cost or 1
        # Any face may be given up, so the dice carry no condition.
        self.die_min = None
        self.die_exact = None
        self.pair = False
        return self


class DicePrice(BaseModel):
    """Rolled dice a card costs on top of its Ember, any faces, matching, or certain ones."""

    count: int = Field(ge=1, le=MAX_SACRIFICE_DICE)
    die_min: Optional[int] = Field(default=None, ge=2, le=12)
    die_exact: Optional[int] = Field(default=None, ge=1, le=12)
    matching: bool = False

    @model_validator(mode="after")
    def _one_condition(self) -> DicePrice:
        if self.count < 2:
            self.matching = False
        if self.matching:
            self.die_min = None
            self.die_exact = None
        elif self.die_exact is not None:
            self.die_min = None
        return self


class BasedOn(BaseModel):
    """The work a copy was made from; stays with the copy when it is shared."""

    name: str = Field(max_length=120)
    author: Optional[str] = Field(default=None, max_length=120)
    version: str = Field(default="1.0", max_length=32)
    # ``origin_id`` of the package entry, or ``CORE:<card id>``.
    origin_id: str = Field(max_length=80)


class CardDefinition(BaseModel):
    """Static definition of a Talewyrd card."""

    id: str
    set_id: str = "CORE"
    name: str
    kind: CardKind
    cost: int = Field(ge=0, le=MAX_EMBER)
    dice_price: Optional[DicePrice] = None
    might: int = Field(default=0, ge=0, le=20)
    endurance: int = Field(default=0, ge=0, le=30)
    duration: Optional[int] = Field(default=None, ge=1, le=10)
    keywords: list[str] = Field(default_factory=list)
    abilities: list[AbilityBlock] = Field(default_factory=list)
    rules_text: str = ""
    flavor: str = ""
    rarity: Rarity = Rarity.COMMON
    origin: str = "base"
    author: Optional[str] = Field(default=None, max_length=120)
    copyright: Optional[str] = Field(default=None, max_length=200)
    license: Optional[str] = Field(default=None, max_length=100)
    license_url: Optional[str] = Field(default=None, max_length=500, pattern=LICENSE_URL_PATTERN)
    age_rating: Optional[int] = Field(default=None, ge=0, le=18)
    version: str = Field(default="1.0", max_length=32)
    image_style: Optional[str] = None
    image_url: Optional[str] = None
    image_prompt: Optional[str] = None
    based_on: Optional[BasedOn] = None
    # ``image_url`` is the player's own picture of an original; never stored or exported.
    personal_art: bool = Field(default=False, exclude=True)

    @field_validator("keywords")
    @classmethod
    def _validate_keywords(cls, values: list[str]) -> list[str]:
        for raw in values:
            parse_keyword(raw)
        return values


def parse_keyword(raw: str) -> tuple[Keyword, int]:
    """Parse a keyword string like ``'SWIFT'`` or ``'TOUGH:2'``."""
    parts = raw.strip().upper().split(":", 1)
    kw = Keyword(parts[0])
    if len(parts) == 1:
        return kw, 1
    value = int(parts[1])
    if value < 1:
        raise ValueError(f"Keyword value in {raw!r} must be >= 1.")
    return kw, value


def has_keyword(keywords: list[str], target: Keyword) -> bool:
    """Return True when ``target`` is present among the given keyword tags."""
    for raw in keywords:
        kw, _ = parse_keyword(raw)
        if kw is target:
            return True
    return False


def keyword_value(keywords: list[str], target: Keyword) -> int:
    """Return the stacked numeric value of ``target`` (0 if absent)."""
    total = 0
    for raw in keywords:
        kw, val = parse_keyword(raw)
        if kw is target:
            total += val
    return total


class DeckEntry(BaseModel):
    card_id: str
    count: int = Field(ge=1, le=10)


class DeckDefinition(BaseModel):
    """A deck list for one rules variant; the dice belong to the duel."""

    id: str
    name: str
    description: str = ""
    variant: RulesVariant = RulesVariant.STANDARD
    cards: list[DeckEntry] = Field(default_factory=list)
    style: Optional[str] = None
    is_starter: bool = False
