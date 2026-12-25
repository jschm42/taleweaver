"""World generation schema of an exit's opening hours (``engine/rules/exit_access.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema


class OpenHoursSchema(WorldBaseSchema):
    """One opening span of a day."""

    from_time: str = Field(..., description="Opens at this 24h clock time, e.g. '08:00'.")
    to_time: str = Field(
        ..., description="Closes at this 24h clock time; may lie after midnight ('02:00')."
    )


class ExitAccessSchema(WorldBaseSchema):
    """When the way from ``from_scene_id`` into ``to_scene_id`` is open; leaving is always free."""

    open_hours: Optional[list[OpenHoursSchema]] = Field(
        None, description="Opening hours, usually one or two spans; null = no fixed hours."
    )
    days: Optional[list[Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]]] = Field(
        None, description="Open only on these weekdays; null = every day."
    )
    requires_npc_present: Optional[str] = Field(
        None,
        description=(
            "NPC ID; the exit is open only while this character is on either side of it "
            "(a shopkeeper inside, a gate guard outside)."
        ),
    )
    closed_text: Optional[str] = Field(
        None, description="What the player sees when it is closed, e.g. 'The shutters are down.'"
    )
