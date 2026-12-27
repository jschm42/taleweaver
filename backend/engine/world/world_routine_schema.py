"""World generation schema of an NPC's daily routine (``engine/rules/npc_routines.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema


class RoutineWindowSchema(WorldBaseSchema):
    """One time window of the day and the scene the NPC spends it in."""

    from_time: str = Field(..., description="Start as 24h clock time, e.g. '08:00'.")
    to_time: str = Field(
        ..., description="End as 24h clock time, e.g. '18:00'; may lie after midnight ('06:00')."
    )
    scene_id: str = Field(..., description="ID of an existing scene.")
    days: Optional[list[Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]]] = Field(
        None, description="Only on these weekdays (the day the window starts on); null = daily."
    )
    position: Optional[str] = Field(
        None, description="Optional place within the scene, e.g. 'behind the counter'."
    )
    activity: Optional[str] = Field(
        None, description="What the NPC does then, in English, e.g. 'kneading dough'."
    )
    outfit: Optional[str] = Field(
        None, description="Optional clothes for this window, e.g. 'a flour-dusted apron'."
    )
