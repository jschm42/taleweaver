"""Shared checks of the library character routes.

Owner check: another user's character answers 404, like a missing one. Room check: a library
holds a limited number of characters.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.library import MAX_LIBRARY_CHARACTERS
from backend.models.user import User
from backend.models.user_character import UserCharacter


async def owned_character(db: AsyncSession, character_id: str, user: User) -> UserCharacter:
    result = await db.execute(
        select(UserCharacter).where(
            UserCharacter.id == character_id, UserCharacter.user_id == user.id
        )
    )
    character = result.scalars().first()
    if not character:
        raise HTTPException(status_code=404, detail="Character not found.")
    return character


async def ensure_room(db: AsyncSession, user: User) -> None:
    count = await db.scalar(
        select(func.count()).select_from(UserCharacter).where(UserCharacter.user_id == user.id)
    )
    if (count or 0) >= MAX_LIBRARY_CHARACTERS:
        raise HTTPException(
            status_code=400,
            detail=f"Your library holds at most {MAX_LIBRARY_CHARACTERS} characters.",
        )
