"""Install a library adventure: fetch its files, build the ``.adz``, run the importer.

The bundle is assembled in memory from the files ``library.json`` lists for the entry.
Import logic is not re-implemented here: ``AdventureTemplateImporter`` already enforces
the zip-bomb limits, manifest validation and conflict detection. After a successful
import the bundle is written to ``settings.adventure_download_dir``, the directory the
update scanner reads, so the installed adventure shows up there like any local file.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.engine.adventures.adventure_import_support import find_existing_template
from backend.engine.adventures.adventure_importer import AdventureTemplateImporter
from backend.services.adventure_library.catalog import LibraryService
from backend.services.adventure_library.models import BLUEPRINT_NAME, LibraryEntry
from backend.services.library_core.bundles import fetch_folder, zip_files

logger = logging.getLogger(__name__)


class AdventureInstallError(Exception):
    """The importer rejected the assembled bundle."""


async def fetch_files(
    entry: LibraryEntry,
    http_client: httpx.AsyncClient | None = None,
    service: LibraryService | None = None,
) -> dict[str, bytes]:
    """Download every listed file of ``entry`` from its source (default: the built-in one).

    The first failure aborts the rest.
    """
    return await fetch_folder(
        service or LibraryService(http_client),
        entry.slug,
        entry.files,
        limit=settings.ADVENTURE_DOWNLOAD_MAX_BYTES,
        label="adventure",
    )


def build_bundle(files: dict[str, bytes]) -> bytes:
    """Zip the files into an ``.adz``; the blueprint goes first, like every exported bundle."""
    return zip_files(files, BLUEPRINT_NAME)


def bundle_path(slug: str) -> Path:
    """``<download dir>/<slug>.adz``; the slug is pattern-validated, containment is re-checked."""
    base = Path(settings.adventure_download_dir).resolve()
    target = (base / f"{slug}.adz").resolve()
    if target.parent != base:
        raise AdventureInstallError(f"bundle path for {slug!r} escapes {base}")
    return target


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _manifest_title(files: dict[str, bytes]) -> str | None:
    try:
        manifest = json.loads(files[BLUEPRINT_NAME].decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    adventure = manifest.get("adventure") if isinstance(manifest, dict) else None
    return adventure.get("title") if isinstance(adventure, dict) else None


async def _store_bundle(entry: LibraryEntry, data: bytes) -> Path:
    """Write the bundle to the download dir and rescan it, so the update scanner sees it."""
    path = bundle_path(entry.slug)
    await asyncio.to_thread(_write_atomic, path, data)

    # Imported lazily: adventure_updates has an import cycle through the API routers.
    from backend.engine.adventures.adventure_updates import scan_available_adventure_files

    await asyncio.to_thread(scan_available_adventure_files, True)
    return path


async def install_entry(
    db: AsyncSession,
    entry: LibraryEntry,
    *,
    owner_id: str,
    http_client: httpx.AsyncClient | None = None,
    service: LibraryService | None = None,
) -> str | None:
    """Fetch, import and store ``entry``; return the template id when resolvable.

    ``service`` names the source the entry was listed in (default: the built-in source).

    ``AdventureConflictError`` from the importer propagates unchanged so the API layer
    can map it to HTTP 409.
    """
    files = await fetch_files(entry, http_client, service)
    data = build_bundle(files)
    imported = await AdventureTemplateImporter.import_adz(
        db, data, owner_id=owner_id, overwrite=True
    )
    if not imported:
        raise AdventureInstallError(f"the importer rejected {entry.slug} {entry.version}")
    await _store_bundle(entry, data)
    logger.info("Installed library adventure %s %s", entry.slug, entry.version)

    title = _manifest_title(files) or entry.title
    template = await find_existing_template(db, owner_id, title, entry.id)
    return template.id if template else None
