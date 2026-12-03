"""Lets the editor's protagonist visual endpoints (prompt, draw, upload) work on hero presets.

A protagonist visual request names its target by id: a preset id draws or uploads that preset's
portrait, any other id the default hero (the template avatar).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.presets import find_preset, normalize_presets
from backend.engine.characters.storage import store_hero_data
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar


class PresetPortraitTarget:
    """Avatar-like view of a preset; setting ``profile_image`` stores it on the template."""

    def __init__(self, adventure: AdventureTemplate, preset: dict[str, Any]) -> None:
        self._adventure = adventure
        self._preset = preset
        self.id = preset["id"]
        self.name = preset["name"]
        self.role = preset["role"]
        self.description = preset["description"]
        self.appearance = preset["appearance"]

    @property
    def profile_image(self) -> Optional[str]:
        return self._preset.get("profile_image")

    @profile_image.setter
    def profile_image(self, url: Optional[str]) -> None:
        presets = deepcopy(normalize_presets(self._adventure.character_presets))
        for preset in (p for p in presets if p["id"] == self.id):
            preset["profile_image"] = url
        store_hero_data(self._adventure, presets=presets)
        self._preset["profile_image"] = url


async def _first_avatar(db: AsyncSession, template_id: str) -> Optional[Avatar]:
    result = await db.execute(
        select(Avatar)
        .where(Avatar.template_id == template_id)
        .order_by(Avatar.created_at.asc(), Avatar.id.asc())
        .limit(1)
    )
    return result.scalars().first()


async def load_protagonist_target(
    db: AsyncSession, template_id: str, target_id: Optional[str]
) -> Any:
    """The preset named ``target_id``, else the template avatar (``None`` without one)."""
    adventure = await db.get(AdventureTemplate, template_id)
    preset = find_preset(
        normalize_presets(getattr(adventure, "character_presets", None)), target_id
    )
    if adventure is not None and preset:
        return PresetPortraitTarget(adventure, preset)
    return await _first_avatar(db, template_id)
