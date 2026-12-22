"""Browse the card sources and install decks and card packs from them.

* ``GET /cards/library/sources``: the sources and the default.
* ``GET /cards/library/catalog`` / ``POST /cards/library/refresh``: the packages of one source.
* ``GET /cards/library/package``: every card of one package, without downloading its artwork.
* ``GET /cards/library/updates``: installed decks and cards with a newer release.
* ``POST /cards/library/install``: installs a package, or returns an import plan when the player
  has something to decide (confirmed with ``POST /cards/import/{import_id}``).

SSRF boundary (CWE-918): every request names a source id and a package id, never a URL.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import build_user_card_catalog
from backend.api.routes.cards_import_flow import import_package, own_collection
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.packages.pending import keep_pending
from backend.engine.cards.packages.plan import build_plan
from backend.engine.cards.packages.preview import needs_answer, plan_preview
from backend.engine.cards.packages.schema import PackageError
from backend.models.user import User
from backend.services.card_library.catalog import CardLibraryService, download_package
from backend.services.card_library.details import load_outline, outline_view
from backend.services.card_library.models import CardLibrary, CardLibraryEntry
from backend.services.card_library.owned import Owned, load_owned
from backend.services.card_library.source_access import CardSources, load_card_sources
from backend.services.card_library.updates import find_updates, load_libraries
from backend.services.library_core.remote_index import LibraryError

router = APIRouter(prefix="/library")
logger = logging.getLogger(__name__)

_SOURCE_QUERY = Query(default="", max_length=60, description="Source id; empty = default")
# Installs in flight per player and package; a second click must not add a deck twice.
_installing: set[tuple[str, str]] = set()


class LibraryInstallRequest(BaseModel):
    """A package id and the source it is listed in; never a URL."""

    id: str = Field(min_length=1, max_length=64)
    source: str = Field(default="", max_length=60)


def _service(sources: CardSources, source_id: str) -> CardLibraryService:
    service = sources.service(source_id)
    if service is None:
        detail = "Unknown card source." if sources.sources else "No card source is set up."
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail)
    return service


async def _load(service: CardLibraryService, *, force_refresh: bool = False) -> CardLibrary:
    try:
        return await service.get_library(force_refresh=force_refresh)
    except LibraryError as exc:
        logger.warning("Card library %s unavailable: %s", service.source.id, exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "This card source is not available right now."
        ) from exc


@contextmanager
def _package_errors(entry: CardLibraryEntry) -> Iterator[None]:
    """Maps a failed download and unusable content to HTTP errors."""
    try:
        yield
    except LibraryError as exc:
        logger.warning("Downloading card package %s failed: %s", entry.slug, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Download failed: {exc}") from exc
    except PackageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def _check_rating(sources: CardSources, age_rating: Optional[int]) -> None:
    if not sources.allows(age_rating):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "The age rating of this package is not allowed here."
        )


async def _find(
    db: AsyncSession, source_id: str, package_id: str
) -> tuple[CardSources, CardLibraryService, CardLibraryEntry]:
    """The listed package, if the age rating policy allows it."""
    sources = await load_card_sources(db)
    service = _service(sources, source_id)
    entry = service.resolve_entry(await _load(service), package_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This package is no longer listed.")
    _check_rating(sources, entry.age_rating)
    return sources, service, entry


def _item(service: CardLibraryService, entry: CardLibraryEntry, owned: Owned) -> dict[str, Any]:
    return {
        **entry.model_dump(mode="json", exclude={"files", "cover", "cards", "format_version"}),
        "cards": [
            card.model_dump(mode="json", exclude={"image", "origin_id"}) for card in entry.cards
        ],
        "cover_url": service.url(entry.folder, entry.cover) if entry.cover else None,
        **owned.state(entry),
    }


async def _catalog(
    db: AsyncSession, user: User, source_id: str, *, force_refresh: bool
) -> dict[str, Any]:
    sources = await load_card_sources(db)
    service = _service(sources, source_id)
    library = await _load(service, force_refresh=force_refresh)
    allowed = [entry for entry in library.packages if sources.allows(entry.age_rating)]
    owned = await load_owned(db, user.id)
    return {
        "source_id": service.source.id,
        "name": library.name,
        "description": library.description,
        "stale": service.is_stale(),
        "packages": [
            _item(service, entry, owned)
            for entry in sorted(allowed, key=lambda item: item.title.casefold())
        ],
        # Only the count leaves the server.
        "rating_hidden": len(library.packages) - len(allowed),
        "max_age_rating": sources.max_age_rating,
    }


@router.get("/sources")
async def get_sources(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    sources = await load_card_sources(db)
    return {
        "sources": [source.model_dump() for source in sources.sources],
        "default_source_id": sources.default_id,
    }


@router.get("/catalog")
async def get_catalog(
    source: str = _SOURCE_QUERY,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await _catalog(db, current_user, source, force_refresh=False)


@router.post("/refresh")
async def refresh_catalog(
    source: str = _SOURCE_QUERY,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """The catalog without the cache."""
    return await _catalog(db, current_user, source, force_refresh=True)


@router.get("/updates")
async def get_updates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """``{decks, cards}`` with a newer release in any source. Nothing is installed."""
    owned = await load_owned(db, current_user.id)
    if not owned.cards and not owned.decks:
        return {"decks": [], "cards": []}
    sources = await load_card_sources(db)
    own = await own_collection(db, current_user)
    libraries = await load_libraries(sources)
    return await run_in_threadpool(find_updates, libraries, sources, owned, own)


@router.get("/package")
async def get_package(
    package_id: str = Query(alias="id", min_length=1, max_length=64),
    source: str = _SOURCE_QUERY,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    sources, service, entry = await _find(db, source, package_id)
    with _package_errors(entry):
        outline = await load_outline(entry, service)
    _check_rating(sources, outline.manifest.package.age_rating)
    return outline_view(outline, await build_user_card_catalog(db, current_user))


@router.post("/install")
async def install_package(
    payload: LibraryInstallRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """``{result, plan}``: one of them is set."""
    sources, service, entry = await _find(db, payload.source, payload.id)
    key = (current_user.id, entry.id)
    if key in _installing:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{entry.title} is already being installed.")
    _installing.add(key)
    try:
        with _package_errors(entry):
            return await _install(db, current_user, sources, service, entry)
    finally:
        _installing.discard(key)


async def _install(
    db: AsyncSession,
    user: User,
    sources: CardSources,
    service: CardLibraryService,
    entry: CardLibraryEntry,
) -> dict[str, Any]:
    user_id = user.id
    data, package = await download_package(entry, service)
    _check_rating(sources, package.info.age_rating)  # the index may say something else
    own = await own_collection(db, user)
    plan = build_plan(package, own)
    preview = await run_in_threadpool(plan_preview, plan, own)
    if needs_answer(preview):
        import_id = await run_in_threadpool(keep_pending, user_id, data, "library")
        return {"result": None, "plan": {"import_id": import_id, **preview}}
    return {"result": await import_package(db, user_id, plan, own), "plan": None}
