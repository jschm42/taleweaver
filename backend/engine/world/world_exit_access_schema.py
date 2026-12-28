"""World generation schema of an exit's opening hours (``engine/rules/exit_access.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema


class OpenHoursSchema(WorldBaseSchema):
    """One span of the day in which the way is open."""

    from_time: str = Field(..., description="Opening as 24h clock time, e.g. '08:00'.")
    to_time: str = Field(
        ...,
        description="Closing as 24h clock time, e.g. '18:00'; may lie after midnight ('02:00').",
    )


class ExitAccessSchema(WorldBaseSchema):
    """When the way from from_scene_id into to_scene_id is open. The way back always is."""

    open_hours: Optional[list[OpenHoursSchema]] = Field(
        None, description="1-4 spans of the day; null when only an NPC decides."
    )
    days: Optional[list[Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]]] = Field(
        None, description="Open only on these weekdays; null = every day."
    )
    requires_npc_present: Optional[str] = Field(
        None,
        description=(
            "ID of an existing NPC who must be in one of the two scenes, e.g. the shopkeeper; "
            "null when nobody is needed."
        ),
    )
    closed_text: Optional[str] = Field(
        None, description="What the player finds when it is closed, one short sentence."
    )
