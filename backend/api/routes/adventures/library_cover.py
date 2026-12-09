"""Cover images of library entries, fetched by the server.

The portal's Content Security Policy only lets the browser load images from TaleWeaver
itself and ``raw.githubusercontent.com``. Covers of every other source are therefore served
through ``GET /library/cover``: the server fetches them with the source's own rules (player
sources only reach public hosts), so players' browsers never contact a source directly.
Only raster images are passed on (no SVG, which could carry script).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.library import load_library, service_for
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.models.user import User
from backend.services.adventure_library import LibraryError
from backend.services.adventure_library.source_access import sources_for_user

router = APIRouter(tags=["Adventures"])
logger = logging.getLogger(__name__)

MAX_COVER_BYTES = 5 * 1024 * 1024
_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif", "image/avif"})


@router.get("/library/cover")
async def get_library_cover(
    source: str = Query(default="", max_length=60),
    entry_id: str = Query(alias="id", min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    service = service_for(await sources_for_user(db, current_user), source)
    entry = service.resolve_entry(await load_library(service), entry_id)
    if entry is None or not entry.cover:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No cover")
    try:
        body, content_type = await service.fetch_asset(
            entry.slug, entry.cover, limit=MAX_COVER_BYTES
        )
    except LibraryError as exc:
        logger.info("Cover of %s unavailable: %s", entry.slug, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Cover unavailable") from exc
    if content_type not in _IMAGE_TYPES:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Cover is not a supported image")
    return Response(
        content=body,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )
