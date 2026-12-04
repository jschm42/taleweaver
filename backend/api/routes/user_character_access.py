"""Owner check for library characters: another user's character answers 404, like a missing one."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
