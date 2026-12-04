"""Library heroes at session start: the selection cards and the sheet a session plays.

A library character is only ever loaded with ``user_id == current_user.id``; another user's id
is answered like a missing one (``404``). Spec: docs/specs/selectable_protagonists.md, 5.3-5.5.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.config_api import _is_t2i_configured
from backend.engine.characters.library_heroes import (
    adventure_reference_ids,
    effective_library_sheet,
    library_card,
    library_character_id,
)
from backend.engine.characters.presets import hero_data
from backend.engine.characters.sheet import normalize_sheet
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldEntity, WorldScene


async def _template_ids(db: AsyncSession, model: Any, template_id: str) -> list[str]:
    result = await db.execute(
        select(model.id).where(model.template_id == template_id, model.session_id.is_(None))
    )
    return [str(row) for row in result.scalars().all()]


async def reference_ids(db: AsyncSession, adventure: Any) -> set[str]:
    """Ids a library talent may name in this adventure."""
    scenes = await _template_ids(db, WorldScene, adventure.id)
    entities = await _template_ids(db, WorldEntity, adventure.id)
    return adventure_reference_ids(adventure, scenes, entities)


def can_redraw_portrait(user: User) -> bool:
    """Image generation is ready for this user (the redraw needs it)."""
    return _is_t2i_configured(user, user.encrypted_api_keys or {})


async def library_cards(db: AsyncSession, adventure: Any, user: User) -> list[dict[str, Any]]:
    """The user's library characters as selection cards, or ``[]`` without ``allow_library``."""
    _presets, selection, _extras = hero_data(adventure)
    if not selection["allow_library"]:
        return []
    result = await db.execute(
        select(UserCharacter)
        .where(UserCharacter.user_id == user.id)
        .order_by(UserCharacter.updated_at.desc())
    )
    sheets = [(c.id, normalize_sheet(c.sheet, sheet_id=c.id)) for c in result.scalars()]
    sheets = [(character_id, sheet) for character_id, sheet in sheets if sheet]
    if not sheets:
        return []
    known = await reference_ids(db, adventure)
    return [library_card(character_id, sheet, selection, known) for character_id, sheet in sheets]


async def library_start_sheet(
    db: AsyncSession, adventure: Any, user: User, hero_id: str
) -> Optional[dict[str, Any]]:
    """The effective sheet of a ``library:<id>`` hero, ``None`` for any other hero id."""
    character_id = library_character_id(hero_id)
    if not character_id:
        return None
    result = await db.execute(
        select(UserCharacter).where(
            UserCharacter.id == character_id, UserCharacter.user_id == user.id
        )
    )
    character = result.scalars().first()
    stored = normalize_sheet(character.sheet, sheet_id=character.id) if character else None
    if not stored:
        raise HTTPException(status_code=404, detail="Character not found.")
    _presets, selection, _extras = hero_data(adventure)
    sheet, _adjusted, _dropped = effective_library_sheet(
        stored, selection, await reference_ids(db, adventure)
    )
    return sheet
