"""Admin endpoints for adventure library sources (``ServerSettings.library_settings``).

The admin adds shared sources (``server:<id>``), picks the default source and can hide the
built-in source. Players see the sources through ``GET /api/adventures/library/sources``
but cannot change them. Source origins also go into the portal's image CSP
(``backend/services/adventure_library/index_csp.py``).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_admin
from backend.core.content_rating import (
    AGE_RATINGS,
    DEFAULT_ALLOW_UNRATED,
    DEFAULT_MAX_AGE_RATING,
)
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.models.user import User
from backend.services.adventure_library.sources import (
    BUILTIN_SOURCE_ID,
    BUILTIN_SOURCE_NAME,
    MAX_SERVER_SOURCES,
    SERVER_PREFIX,
    LibrarySettings,
    SourceUrlError,
    StoredSource,
    builtin_source,
    normalize_library_settings,
    normalize_source_url,
    unique_ids,
)

router = APIRouter(prefix="/settings/library", tags=["Settings"])


class ServerSourceInput(BaseModel):
    id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=500)


class LibrarySettingsPayload(BaseModel):
    builtin_enabled: bool = True
    default_source_id: str = Field(default=BUILTIN_SOURCE_ID, max_length=60)
    sources: list[ServerSourceInput] = Field(default_factory=list, max_length=MAX_SERVER_SOURCES)
    max_age_rating: int = DEFAULT_MAX_AGE_RATING
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED


def _public(config: LibrarySettings) -> dict[str, Any]:
    """The stored settings plus the built-in source, which the admin cannot edit."""
    builtin = builtin_source()
    return {
        **config.model_dump(),
        "builtin": {"id": BUILTIN_SOURCE_ID, "name": BUILTIN_SOURCE_NAME, "url": builtin.url},
    }


def _stored(item: ServerSourceInput) -> StoredSource:
    """Sources may point to internal hosts (a LAN mirror), but must use https."""
    try:
        data: dict[str, Any] = {
            "name": item.name,
            "url": normalize_source_url(item.url),
        }
        if item.id:
            data["id"] = item.id
        return StoredSource.model_validate(data)
    except (SourceUrlError, ValidationError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{item.name}: {exc}") from exc


def _validated(payload: LibrarySettingsPayload) -> LibrarySettings:
    sources = unique_ids([_stored(item) for item in payload.sources])
    shared_ids = [f"{SERVER_PREFIX}{source.id}" for source in sources]
    if payload.builtin_enabled:
        shared_ids.insert(0, BUILTIN_SOURCE_ID)
    if shared_ids and payload.default_source_id not in shared_ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The default source must be the built-in source or one of the server sources",
        )
    if payload.max_age_rating not in AGE_RATINGS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"max_age_rating must be one of {AGE_RATINGS}",
        )
    return LibrarySettings(
        builtin_enabled=payload.builtin_enabled,
        default_source_id=payload.default_source_id if shared_ids else "",
        sources=sources,
        max_age_rating=payload.max_age_rating,
        allow_unrated=payload.allow_unrated,
    )


@router.get("")
async def get_library_settings(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    server = await read_server_settings(db)
    return _public(normalize_library_settings(server.library_settings))


@router.put("")
async def update_library_settings(
    payload: LibrarySettingsPayload,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    config = _validated(payload)
    server = await get_server_settings_for_update(db)
    server.library_settings = config.model_dump()
    await db.commit()
    return _public(config)
