"""Lets the editor's protagonist visual endpoints (prompt, draw, upload) work on characters.

A protagonist visual request names its character by id; an unknown or missing id means the
preselected character. An old-model adventure is stored as a roster first, so the portrait
lands on the character.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import ensure_roster, update_character_now
from backend.models.adventure_template import AdventureTemplate


class CharacterPortraitTarget:
    """Avatar-like view of a character; setting ``profile_image`` stores it on the template."""

    def __init__(self, adventure: AdventureTemplate, character: dict[str, Any]) -> None:
        self._adventure = adventure
        self._character = character
        self.id = character["id"]
        self.name = character["name"]
        self.role = character["role"]
        self.description = character["description"]
        self.appearance = character["appearance"]

    @property
    def profile_image(self) -> Optional[str]:
        return self._character.get("profile_image")

    @profile_image.setter
    def profile_image(self, url: Optional[str]) -> None:
        def _set(character: dict[str, Any]) -> None:
            character["profile_image"] = url

        update_character_now(self._adventure, self.id, _set)
        self._character["profile_image"] = url


async def load_protagonist_target(
    db: AsyncSession, template_id: str, target_id: Optional[str]
) -> Optional[CharacterPortraitTarget]:
    """The character named ``target_id`` (else the preselected one); ``None`` without any."""
    adventure = await db.get(AdventureTemplate, template_id)
    if adventure is None:
        return None
    characters, selection = await ensure_roster(db, adventure)
    character = find_preset(characters, target_id) or find_preset(
        characters, selection["default_hero_id"]
    )
    return CharacterPortraitTarget(adventure, character) if character else None
