"""Library sources for the portal's source picker.

``GET /library/sources`` lists the built-in and admin sources with the default source.
``GET /library/image-origins`` gives the origins the image CSP must allow (dev server).
Sources are managed by admins only (``/api/settings/library``).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.models.user import User
from backend.services.adventure_library.source_access import load_sources
from backend.services.library_origins import library_image_origins

router = APIRouter(tags=["Adventures"])


@router.get("/library/sources")
async def get_library_sources(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    sources = await load_sources(db)
    return {
        "sources": [source.model_dump() for source in sources.sources],
        "default_source_id": sources.default_id,
    }


@router.get("/library/image-origins")
async def get_library_image_origins(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Origins the portal's image CSP must allow for library covers (adventures and cards).

    No sign-in: the Vite dev server reads it while serving ``index.html``, before anyone is
    signed in. The same origins are public in every served ``index.html`` anyway.
    """
    return {"origins": await library_image_origins(db)}
