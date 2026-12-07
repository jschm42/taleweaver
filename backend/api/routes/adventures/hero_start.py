"""Session start with the chosen hero: library heroes and the optional portrait redraw.

Spec: docs/specs/selectable_protagonists.md, sections 5.1 and 5.5.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.library_hero_flow import (
    can_redraw_portrait,
    library_start_sheet,
)
from backend.api.routes.adventures.portrait_redraw import schedule_portrait_redraw
from backend.api.routes.adventures.session_starter import start_session
from backend.engine.characters.presets import hero_data
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User


async def start_with_hero(
    db: AsyncSession,
    adventure: AdventureTemplate,
    user: User,
    hero_id: str,
    redraw_portrait: bool = False,
) -> dict:
    """Starts the session; a library hero plays its effective sheet (``404`` if not owned).

    The redraw runs only for a library hero, when the adventure allows it and image generation
    is configured; the start never waits for it.
    """
    sheet = await library_start_sheet(db, adventure, user, hero_id)
    result = await start_session(db, adventure, user, hero_id, sheet)
    allowed = hero_data(adventure)[1]["allow_portrait_redraw"]
    if sheet and redraw_portrait and allowed and can_redraw_portrait(user):
        schedule_portrait_redraw(result["game_id"], user.id)
    return result
