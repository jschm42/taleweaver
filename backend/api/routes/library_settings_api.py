"""Admin endpoints for adventure library sources (``ServerSettings.library_settings``).

The admin adds shared sources (``server:<id>``), picks the default source and can hide the
built-in source. Players see the sources through ``GET /api/adventures/library/sources``
but cannot change them. Source origins also go into the portal's image CSP
(``backend/services/adventure_library/index_csp.py``).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.library_source_payload import (
    SourceSettingsPayload,
    public_source_settings,
    validated_sources,
)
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
    LibrarySettings,
    builtin_source,
    normalize_library_settings,
)

router = APIRouter(prefix="/settings/library", tags=["Settings"])


class LibrarySettingsPayload(SourceSettingsPayload):
    max_age_rating: int = DEFAULT_MAX_AGE_RATING
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED
    enforce_age_rating_everywhere: bool = False


def _public(config: LibrarySettings) -> dict[str, Any]:
    return public_source_settings(config, builtin_source())


def _validated(payload: LibrarySettingsPayload) -> LibrarySettings:
    sources = validated_sources(payload)
    if payload.max_age_rating not in AGE_RATINGS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"max_age_rating must be one of {AGE_RATINGS}",
        )
    return LibrarySettings(
        **sources.model_dump(),
        max_age_rating=payload.max_age_rating,
        allow_unrated=payload.allow_unrated,
        enforce_age_rating_everywhere=payload.enforce_age_rating_everywhere,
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
