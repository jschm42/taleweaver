"""Library sources of the current player: list all, replace the player's own.

``GET /library/sources`` lists the built-in, admin and own sources with the default source.
``PUT /library/sources`` replaces only the player's own sources (``user:<id>``); built-in and
admin sources are read-only here and managed in ``/api/settings/library``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.global_settings import personal_game_settings
from backend.models.user import User
from backend.services.adventure_library.source_access import UserSources, sources_for_user
from backend.services.adventure_library.sources import (
    MAX_USER_SOURCES,
    USER_SOURCES_KEY,
    SourceUrlError,
    StoredSource,
    normalize_source_url,
    unique_ids,
)

router = APIRouter(tags=["Adventures"])


class UserSourceInput(BaseModel):
    """One own source; ``id`` is kept when given, else assigned by the server."""

    id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=500)


class UserSourcesPayload(BaseModel):
    sources: list[UserSourceInput] = Field(default_factory=list, max_length=MAX_USER_SOURCES)


def sources_view(sources: UserSources) -> dict[str, Any]:
    """Every source the player can pick, with who may edit it."""
    return {
        "sources": [
            {**source.model_dump(), "editable": source.kind == "user"} for source in sources.sources
        ],
        "default_source_id": sources.default_id,
        "allow_user_sources": sources.config.allow_user_sources,
    }


def _stored(item: UserSourceInput) -> StoredSource:
    try:
        url = normalize_source_url(item.url)
    except SourceUrlError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{item.name}: {exc}") from exc
    data: dict[str, Any] = {"name": item.name, "url": url}
    if item.id:
        data["id"] = item.id
    try:
        return StoredSource.model_validate(data)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.get("/library/sources")
async def get_library_sources(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return sources_view(await sources_for_user(db, current_user))


@router.put("/library/sources")
async def put_library_sources(
    payload: UserSourcesPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Replace the player's own sources; refused when the admin switched them off."""
    current = await sources_for_user(db, current_user)
    if not current.config.allow_user_sources:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Own library sources are switched off")
    stored = unique_ids([_stored(item) for item in payload.sources])
    current_user.game_settings = {
        **personal_game_settings(current_user.game_settings),
        USER_SOURCES_KEY: [source.model_dump() for source in stored],
    }
    flag_modified(current_user, "game_settings")
    await db.commit()
    await db.refresh(current_user)
    return sources_view(await sources_for_user(db, current_user))
