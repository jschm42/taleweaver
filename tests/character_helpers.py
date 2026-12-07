"""Test helper: read an adventure's preselected character the way the editor writes it."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.character_view import CharacterAvatar
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import load_roster
from backend.models.adventure_template import AdventureTemplate


async def template_character(
    db: AsyncSession, template_id: str, character_id: Optional[str] = None
) -> Optional[Any]:
    """The character (else the preselected one) as an avatar view, ``None`` without any."""
    adventure = await db.get(AdventureTemplate, template_id)
    if adventure is None:
        return None
    characters, selection = await load_roster(db, adventure)
    sheet = find_preset(characters, character_id or selection["default_hero_id"])
    return CharacterAvatar(adventure, sheet) if sheet else None
