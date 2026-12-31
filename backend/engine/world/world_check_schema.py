"""World generation schema of the dice checks an author places (``engine/checks/authored.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema


class CheckBonusSchema(WorldBaseSchema):
    """A circumstance that makes the check easier or harder."""

    label: str = Field(..., description="What helps or hinders, shown to the player, max 60 chars.")
    value: int = Field(..., description="-4 to 4; 2 is the usual size.")
    condition: Optional[str] = Field(
        None, description="Python guard; the bonus counts while it is True. Null = always."
    )


class CheckOutcomesSchema(WorldBaseSchema):
    """One short stage direction per result; null where the narrator decides."""

    critical: Optional[str] = Field(None, description="An outstanding success.")
    success: Optional[str] = Field(None, description="A plain success.")
    narrow: Optional[str] = Field(None, description="Success at a price: name the price.")
    failure: Optional[str] = Field(None, description="A plain failure: what it costs.")
    fumble: Optional[str] = Field(None, description="The worst failure.")


class AuthoredCheckSchema(WorldBaseSchema):
    """Something the player may attempt in their own words; the engine rolls a d20 for it."""

    id: str = Field(..., description="Short UPPER_SNAKE_CASE id, unique on its owner.")
    attempt: str = Field(
        ...,
        description="What the player tries, in English, e.g. 'Talk Brom into opening the gate'.",
    )
    stat: Literal["strength", "dexterity", "intelligence", "wisdom", "charisma"] = Field(
        "charisma", description="Persuade and deceive: charisma; intimidate: strength."
    )
    difficulty: Literal["easy", "medium", "hard", "very_hard"] = Field(
        "medium", description="medium is the usual one."
    )
    guard_expression: Optional[str] = Field(
        None, description="Python guard; the check exists while it is True. Null = always."
    )
    bonuses: Optional[list[CheckBonusSchema]] = Field(None, description="Null for none.")
    secret: Optional[str] = Field(
        None,
        description=(
            "What a success reveals, in English. The Game Master learns it after the success only, "
            "so do not give it away in any description."
        ),
    )
    outcomes: Optional[CheckOutcomesSchema] = Field(None, description="Null for none.")
    retry: Optional[bool] = Field(
        None, description="True: may be tried again although nothing has changed."
    )
    on_success_script: Optional[str] = Field(
        None, description="Python script after a success; `check['grade']` is the result."
    )
    on_failure_script: Optional[str] = Field(None, description="Python script after a failure.")
