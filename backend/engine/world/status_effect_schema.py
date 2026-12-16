"""World-generation schemas for declarative status effects and consumable triggers."""

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema


class ConsumableApplyStatusSchema(WorldBaseSchema):
    """Status effect applied when consuming an item."""

    effect_id: str = Field(..., description="ID of a status effect defined in status_effects.")
    duration_ticks: Optional[int] = Field(
        default=None,
        description="Optional duration override in ticks (null uses the status effect default).",
    )
    tick_interval_ticks: Optional[int] = Field(
        default=None,
        description="Optional tick interval override in ticks (null uses the status effect default).",
    )
    stacks: int = Field(default=1, description="Number of stacks to apply (default 1).")
    chance: float = Field(default=1.0, description="Probability from 0.0 to 1.0 (default 1.0).")


class StatusEffectSchema(WorldBaseSchema):
    """Adventure-wide declarative status effect definition (manifest 1.7.0)."""

    id: str = Field(..., description="Unique UPPER_SNAKE_CASE ID (e.g. POISONED, REGENERATING).")
    name: str = Field(..., description="Display name shown to the player and GM.")
    description: str = Field(default="", description="Player-facing description of the effect.")
    category: str = Field(
        default="debuff",
        description="Category for group curing: poison, disease, ailment, need, buff, debuff, or curse.",
    )
    icon: str = Field(default="", description="Optional icon identifier (e.g. biohazard).")
    color: str = Field(default="", description="Optional hex color (e.g. #22c55e).")
    duration_ticks: Optional[int] = Field(
        default=None,
        description="Total duration in ticks; null means persistent until cured.",
    )
    tick_interval_ticks: Optional[int] = Field(
        default=None,
        description="Ticks between periodic triggers; null for passive effects without ticks.",
    )
    max_ticks: Optional[int] = Field(
        default=None,
        description="Optional maximum number of periodic ticks before expiring.",
    )
    tick_mode: Literal["time_ticks", "turns"] = Field(
        default="time_ticks",
        description="'time_ticks' (advances with clock) or 'turns' (advances on turn boundaries).",
    )
    stacking: Literal["refresh", "stack", "ignore"] = Field(
        default="refresh",
        description="Re-application behavior: 'refresh', 'stack', or 'ignore'.",
    )
    max_stacks: int = Field(default=1, description="Maximum stacks when stacking is 'stack'.")
    on_apply_effects: Optional[dict[str, int | str]] = Field(
        default=None,
        description="Immediate hp/stamina/mana delta or dice formula on activation.",
    )
    tick_effects: Optional[dict[str, int | str]] = Field(
        default=None,
        description="Periodic hp/stamina/mana delta or dice formula per tick.",
    )
    stat_modifiers: Optional[dict[str, int]] = Field(
        default=None,
        description="Temporary RPG stat/armor_class modifiers while active.",
    )
    cure_tags: list[str] = Field(
        default_factory=list,
        description="Tags that consumables can match via cure_tags (e.g. ['antidote']).",
    )
    gm_narration_hint: str = Field(
        default="",
        description="Short hint shown to the Game Master while this status effect is active.",
    )
    on_apply_script: str = Field(default="", description="Optional script executed on apply.")
    on_tick_script: str = Field(default="", description="Optional script executed on each tick.")
    on_expire_script: str = Field(default="", description="Optional script executed on expiration.")
    on_cure_script: str = Field(default="", description="Optional script executed when cured.")
