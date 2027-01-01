"""World generation schema of a scene spawner (``engine/rules/spawners.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.schema_base import WorldBaseSchema
from backend.engine.world.world_access_schema import OpenHoursSchema


class SceneSpawnerSchema(WorldBaseSchema):
    """Keeps a scene filled with copies of a pool NPC, without a script."""

    npc_id: str = Field(..., description="ID of an NPC with `is_template: true`.")
    count: int = Field(1, description="How many copies are there at most (1-10).")
    position: Optional[str] = Field(
        None, description="Place within the scene, e.g. 'between the willows'."
    )
    open_hours: Optional[list[OpenHoursSchema]] = Field(
        None, description="Only at these hours, e.g. 22:00 to 05:00; null = always."
    )
    days: Optional[list[Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]]] = Field(
        None, description="Only on these weekdays; null = every day."
    )
    guard_expression: Optional[str] = Field(
        None,
        description=(
            "Python condition with `tw`, e.g. \"tw.vars.get('pact') != True\"; while it is False "
            "the copies are gone. Null = no condition."
        ),
    )
    respawn_after: Optional[str] = Field(
        None,
        description=(
            "Time until a defeated copy is replaced, e.g. '8h' or '1d'; null = a defeated copy is "
            "never replaced."
        ),
    )
