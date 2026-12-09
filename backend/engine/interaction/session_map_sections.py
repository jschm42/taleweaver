"""Attach the world sections (regions) to a player's map payload.

Shared by the map endpoint (``api/routes/map_api.py``), ``GET /chat`` and the turn
pipeline's map payload: a session reads its own frozen adventure copy and world rows,
a template map reads the template.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.interaction.map_sections import attach_sections
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.session_adventure import load_session_adventure
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldScene


async def _scene_sections(
    db: AsyncSession, template_id: str, session_id: Optional[str]
) -> dict[str, Optional[str]]:
    """scene id -> section id, from the session's own world copy or from the template."""
    if session_id:
        query = select(WorldScene.id, WorldScene.section_id).where(
            WorldScene.session_id == session_id
        )
    else:
        query = select(WorldScene.id, WorldScene.section_id).where(
            WorldScene.template_id == template_id, WorldScene.session_id.is_(None)
        )
    return {row.id: row.section_id for row in (await db.execute(query)).all()}


async def _map_adventure(
    db: AsyncSession, template_id: str, session_id: Optional[str], state: Any = None
) -> Any:
    """Where the map's sections come from: the session's frozen copy, else the template."""
    if session_id:
        resolved = state or await AdventureLogic.resolve_session_state(db, session_id)
        return await load_session_adventure(db, resolved)
    return await db.get(AdventureTemplate, template_id)


async def attach_map_sections(
    db: AsyncSession,
    map_dict: dict[str, Any],
    template_id: str,
    session_id: Optional[str] = None,
    state: Any = None,
) -> dict[str, Any]:
    """Attach discovered regions, inter-region links, and world_map_layout to a map payload."""
    adventure = await _map_adventure(db, template_id, session_id, state=state)
    attach_sections(
        map_dict,
        await _scene_sections(db, template_id, session_id),
        getattr(adventure, "world_sections", None),
    )
    map_dict["world_map_layout"] = getattr(adventure, "world_map_layout", None)
    return map_dict
