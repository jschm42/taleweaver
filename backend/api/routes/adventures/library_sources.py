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
from backend.services.adventure_library.index_csp import image_origins
from backend.services.adventure_library.source_access import library_settings, load_sources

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
    """Origins the portal's image CSP must allow for library covers.

    No sign-in: the Vite dev server reads it while serving ``index.html``, before anyone is
    signed in. The same origins are public in every served ``index.html`` anyway.
    """
    return {"origins": image_origins(await library_settings(db))}
