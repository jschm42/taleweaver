"""World-generation schemas for resting rules and TIME_SKIP items (docs/specs/resting.md)."""

from typing import Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema

_DURATION = (
    "a duration ('6h', '1h 30m'; a bare number counts hours, or units in unit-based time systems)"
)


class RestEffectsSchema(WorldBaseSchema):
    hp_per_hour: int = Field(0, ge=0, le=100, description="Percent of max HP restored per hour.")
    stamina_per_hour: int = Field(
        0, ge=0, le=100, description="Percent of max stamina restored per hour."
    )
    mana_per_hour: int = Field(
        0, ge=0, le=100, description="Percent of max mana restored per hour."
    )
    apply_status_effects: list[str] = Field(
        default_factory=list, description="Status effect IDs set after an undisturbed rest."
    )
    cure_status_effects: list[str] = Field(
        default_factory=list, description="Status effect IDs removed after an undisturbed rest."
    )
    min_duration: str = Field(
        "", description=f"Status effects only change after at least this long: {_DURATION}, or ''."
    )


class RestingSchema(WorldBaseSchema):
    enabled: bool = Field(True, description="False forbids resting, also with TIME_SKIP items.")
    command_enabled: bool = Field(
        True,
        description="Whether the player may rest anywhere with /rest; false = only with TIME_SKIP items.",
    )
    min_duration: str = Field("", description=f"Shortest /rest: {_DURATION}, or ''.")
    max_duration: str = Field("", description=f"Longest /rest (at most 24h): {_DURATION}, or ''.")
    effects: Optional[RestEffectsSchema] = Field(
        default=None, description="What every rest restores or changes; null = nothing."
    )


class TimeSkipOptionSchema(WorldBaseSchema):
    label: str = Field(
        ..., description="What the player picks, max 60 characters, e.g. 'Sleep for 6 hours'."
    )
    duration: str = Field(
        ...,
        description=(
            f"How far the clock moves: {_DURATION}, 'until 07:00', 'until morning' "
            "(dawn, morning, noon, dusk, night, midnight), or back in time with '-2h' / "
            "'back to 20:00'."
        ),
    )


class TimeSkipSchema(WorldBaseSchema):
    options: list[TimeSkipOptionSchema] = Field(
        default_factory=list, description="Ready-made choices (max 12)."
    )
    free_choice: bool = Field(
        False, description="Also lets the player pick any time from min_duration to max_duration."
    )
    min_duration: str = Field(
        "30m", description="Free choice: smallest jump; negative ('-12h') allows going back."
    )
    max_duration: str = Field("24h", description="Free choice: largest jump.")
    effects: Optional[RestEffectsSchema] = Field(
        default=None,
        description="This item's own rest effects; null = the adventure's `resting.effects`.",
    )
