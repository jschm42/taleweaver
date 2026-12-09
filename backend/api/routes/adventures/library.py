"""Adventure library API: browse the ``library.json`` of a source and install from it.

Every request names a source id (``official``, ``server:<id>``, ``user:<id>``; empty = the
admin's default source) and library entry ids. SSRF boundary (CWE-918): no endpoint here
accepts a URL. File URLs are built server-side from the source's stored base URL and the
validated index; player sources only reach public hosts (``url_guard.py``). Players manage
their own sources in ``library_sources.py``.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.adventures.adventure_importer import AdventureConflictError
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.services.adventure_library import (
    AdventureInstallError,
    AdventureLibrary,
    LibraryEntry,
    LibraryError,
    LibraryItemView,
    LibraryService,
    install_entry,
    is_newer_version,
    is_version_at_least,
)
from backend.services.adventure_library.source_access import UserSources, sources_for_user
from backend.services.adventure_library.sources import LibrarySource, find_source
from backend.services.adventure_library.updates import fresh_libraries, newest_update

router = APIRouter(tags=["Adventures"])
logger = logging.getLogger(__name__)

# Entry ids with an install in flight; a second click must not import twice in parallel.
_installing: set[str] = set()
_SOURCE_QUERY = Query(default="", max_length=60, description="Source id; empty = default")


class LibraryInstallRequest(BaseModel):
    """A library entry id and the source it is listed in; never a URL."""

    id: str = Field(min_length=1, max_length=200)
    source: str = Field(default="", max_length=60)


def _make_service(source: LibrarySource) -> LibraryService:
    """One service per request; the cache behind it is shared per source URL."""
    return LibraryService(source=source)


def service_for(sources: UserSources, source_id: str) -> LibraryService:
    wanted = source_id or sources.default_id
    source = find_source(sources.sources, wanted) if wanted else None
    if source is None:
        detail = "Unknown library source" if wanted else "No adventure library source is set up"
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail)
    return _make_service(source)


async def _installed_versions(
    db: AsyncSession, owner_id: str, origin_ids: list[str]
) -> dict[str, str | None]:
    """Map ``origin_id`` -> highest installed version of this owner, in one query."""
    if not origin_ids:
        return {}
    result = await db.execute(
        select(AdventureTemplate.origin_id, AdventureTemplate.version).where(
            AdventureTemplate.owner_id == owner_id,
            AdventureTemplate.origin_id.in_(origin_ids),
        )
    )
    installed: dict[str, str | None] = {}
    for origin_id, version in result.all():
        current = installed.get(origin_id)
        if current is None or is_version_at_least(version or "", current):
            installed[origin_id] = version
    return installed


# Covers of sources outside the portal's CSP are served by ``library_cover.py``.
COVER_PATH = "/api/adventures/library/cover"
# Hosts the portal's CSP allows for images; covers there are linked directly.
_DIRECT_IMAGE_HOSTS = frozenset({"raw.githubusercontent.com"})


def cover_url(service: LibraryService, entry: LibraryEntry) -> str | None:
    """Where the browser loads the cover of ``entry``: directly, or through the server."""
    if not entry.cover:
        return None
    direct = service.url(entry.slug, entry.cover)
    if urlsplit(direct).hostname in _DIRECT_IMAGE_HOSTS:
        return direct
    return f"{COVER_PATH}?{urlencode({'source': service.source.id, 'id': entry.id})}"


def _item_view(
    service: LibraryService, entry: LibraryEntry, installed_version: str | None
) -> LibraryItemView:
    return LibraryItemView(
        entry=entry,
        cover_url=cover_url(service, entry),
        installed_version=installed_version,
        update_available=is_newer_version(entry.version, installed_version),
    )


async def _library_response(
    service: LibraryService, library: AdventureLibrary, db: AsyncSession, owner_id: str
) -> dict[str, Any]:
    installed = await _installed_versions(db, owner_id, [e.id for e in library.adventures])
    items = [_item_view(service, entry, installed.get(entry.id)) for entry in library.adventures]
    items.sort(key=lambda item: item.entry.title.casefold())
    return {
        "items": [item.model_dump(mode="json") for item in items],
        "stale": service.is_stale(),
        "source_id": service.source.id,
        "library_name": library.name,
        "library_description": library.description,
    }


async def load_library(service: LibraryService, *, force_refresh: bool = False) -> AdventureLibrary:
    try:
        return await service.get_library(force_refresh=force_refresh)
    except LibraryError as exc:
        logger.warning("Adventure library %s unavailable: %s", service.source.id, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Adventure library unavailable") from exc


async def _catalog(
    db: AsyncSession, user: User, source_id: str, *, force_refresh: bool
) -> dict[str, Any]:
    service = service_for(await sources_for_user(db, user), source_id)
    library = await load_library(service, force_refresh=force_refresh)
    return await _library_response(service, library, db, user.id)


@router.get("/library/catalog")
async def get_library_catalog(
    source: str = _SOURCE_QUERY,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return the entries of one source merged with the caller's install state."""
    return await _catalog(db, current_user, source, force_refresh=False)


@router.post("/library/refresh")
async def refresh_library_catalog(
    source: str = _SOURCE_QUERY,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Bypass the cache, then return the same view as ``GET /library/catalog``."""
    return await _catalog(db, current_user, source, force_refresh=True)


@router.get("/library/updates")
async def get_library_updates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Installed adventures of the caller that have a newer version in one of their sources.

    Uses the cached catalogs like ``GET /library/catalog``. The portal calls this in the
    background, so unreachable sources are skipped instead of failing the request.
    """
    sources = await sources_for_user(db, current_user)
    services = [_make_service(source) for source in sources.sources]
    libraries = await fresh_libraries(services)
    stale = len(libraries) < len(services) or any(s.is_stale() for s, _ in libraries)
    ids = list({entry.id for _, library in libraries for entry in library.adventures})
    if not ids:
        return {"updates": [], "stale": stale}
    result = await db.execute(
        select(AdventureTemplate).where(
            AdventureTemplate.owner_id == current_user.id,
            AdventureTemplate.origin_id.in_(ids),
        )
    )
    updates = []
    for template in result.scalars().all():
        found = newest_update(template, libraries)
        if found is not None:
            service, entry = found
            updates.append(
                {
                    "template_id": template.id,
                    "library_id": entry.id,
                    "version": entry.version,
                    "source_id": service.source.id,
                }
            )
    return {"updates": updates, "stale": stale}


@router.post("/library/install")
async def install_library_adventure(
    payload: LibraryInstallRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Download one adventure from a library source and import it; returns when done."""
    service = service_for(await sources_for_user(db, current_user), payload.source)
    entry = service.resolve_entry(await load_library(service), payload.id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown library id: {payload.id}")
    if entry.id in _installing:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{entry.title} is already being installed")

    _installing.add(entry.id)
    try:
        template_id = await install_entry(db, entry, owner_id=current_user.id, service=service)
    except LibraryError as exc:
        logger.warning("Downloading %s failed: %s", entry.slug, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Download failed: {exc}") from exc
    except AdventureInstallError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except AdventureConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{exc.title} already exists") from exc
    finally:
        _installing.discard(entry.id)
    return {"template_id": template_id, "version": entry.version}
