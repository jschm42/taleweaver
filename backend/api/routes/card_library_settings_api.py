"""Admin endpoints for card sources (``ServerSettings.card_library_settings``).

The card counterpart of ``library_settings_api.py``. The age rating policy is not repeated
here: ``/settings/library`` sets it for the whole server.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import require_talewyrd_enabled
from backend.api.routes.library_source_payload import (
    SourceSettingsPayload,
    public_source_settings,
    validated_sources,
)
from backend.core.auth import get_current_admin
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.models.user import User
from backend.services.card_library.catalog import CardLibraryService, builtin_source
from backend.services.card_library.source_access import load_card_sources, normalize_card_settings
from backend.services.library_core.remote_index import LibraryError
from backend.services.library_core.sources import (
    LibrarySource,
    SourceUrlError,
    normalize_source_url,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/settings/card-library",
    tags=["Settings"],
    dependencies=[Depends(require_talewyrd_enabled)],
)


class SourceTestPayload(BaseModel):
    url: str = Field(min_length=1, max_length=500)


def _make_service(source: LibrarySource) -> CardLibraryService:
    return CardLibraryService(source=source)


@router.get("")
async def get_card_library_settings(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    server = await read_server_settings(db)
    config = normalize_card_settings(server.card_library_settings)
    return public_source_settings(config, builtin_source())


@router.put("")
async def update_card_library_settings(
    payload: SourceSettingsPayload,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    config = validated_sources(payload)
    server = await get_server_settings_for_update(db)
    server.card_library_settings = config.model_dump()
    await db.commit()
    return public_source_settings(config, builtin_source())


@router.post("/test")
async def test_card_source(
    payload: SourceTestPayload,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    """Loads the index below a URL the admin is about to save. Nothing is stored or cached."""
    try:
        url = normalize_source_url(payload.url)
    except SourceUrlError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    source = LibrarySource(id="test", name="Test", url=url, kind="server")
    try:
        library = await _make_service(source).probe()
    except LibraryError as exc:
        logger.info("Testing a card source failed: %s", exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"The card index could not be loaded: {exc}"
        ) from exc
    policy = await load_card_sources(db)
    kinds = [entry.kind for entry in library.packages]
    return {
        "name": library.name,
        "decks": kinds.count("deck"),
        "card_packs": kinds.count("cards"),
        "skipped": library.skipped,
        "rating_hidden": sum(not policy.allows(entry.age_rating) for entry in library.packages),
    }
