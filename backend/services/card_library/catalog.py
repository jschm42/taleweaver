"""The card index of one source, and the download of one package.

Fetching, caching and commit pinning live in ``library_core/remote_index.py``.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, ClassVar, Optional

from backend.core.config import settings
from backend.engine.cards.packages.content import LoadedPackage
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import (
    MANIFEST_NAME,
    MAX_PACKAGE_BYTES,
    SUFFIXES,
    PackageError,
)
from backend.services.card_library.models import CardLibrary, CardLibraryEntry
from backend.services.library_core.bundles import fetch_folder, zip_files
from backend.services.library_core.remote_index import (
    RemoteIndexService,
    index_cache_file,
    index_text,
    parse_entries,
)
from backend.services.library_core.sources import BUILTIN_SOURCE_ID, LibrarySource

INDEX_FILE = "card-library.json"
BUILTIN_SOURCE_NAME = "TaleWeaver Cards"

# Process-wide caches, one per source base URL.
_CACHES: dict[str, dict[str, Any]] = {}


def builtin_source() -> LibrarySource:
    return LibrarySource(
        id=BUILTIN_SOURCE_ID,
        name=BUILTIN_SOURCE_NAME,
        url=settings.CARD_LIBRARY_URL.rstrip("/"),
        kind="builtin",
    )


def parse_card_library(payload: Any) -> CardLibrary:
    """Validate a decoded index; broken entries are skipped and counted."""
    packages = parse_entries(payload, "packages", CardLibraryEntry)
    return CardLibrary(
        name=index_text(payload, "name", 80),
        description=index_text(payload, "description", 500),
        packages=packages,
        skipped=len(payload["packages"]) - len(packages),
    )


class CardLibraryService(RemoteIndexService[CardLibrary]):
    """The card index of one source (the built-in source when none is given)."""

    index_file: ClassVar[str] = INDEX_FILE
    caches: ClassVar[dict[str, dict[str, Any]]] = _CACHES

    def builtin(self) -> LibrarySource:
        return builtin_source()

    def parse(self, payload: Any) -> CardLibrary:
        return parse_card_library(payload)

    def cache_file(self) -> Path:
        return index_cache_file("card_library", self.base, settings.CARD_LIBRARY_URL)

    @staticmethod
    def resolve_entry(library: CardLibrary, package_id: str) -> Optional[CardLibraryEntry]:
        return next((entry for entry in library.packages if entry.id == package_id), None)


async def download_package(
    entry: CardLibraryEntry, service: CardLibraryService
) -> tuple[bytes, LoadedPackage]:
    """``entry`` as a ``.cardz`` / ``.deckz`` archive and its checked content.

    Raises ``LibraryError`` for a failed download and ``PackageError`` for content that a
    manual import would refuse as well.
    """
    files = await fetch_folder(
        service, entry.folder, entry.files, limit=MAX_PACKAGE_BYTES, label="package"
    )
    data = await asyncio.to_thread(zip_files, files, MANIFEST_NAME)
    package = await asyncio.to_thread(read_package, data, entry.slug + SUFFIXES[entry.kind])
    if str(package.info.origin_id) != entry.id:
        raise PackageError("The package does not match its entry in the library.")
    package.set_origin("library")
    return data, package
