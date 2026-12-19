"""The adventure index: ``library.json`` of one library source.

Fetching, caching and commit pinning live in ``library_core/remote_index.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar, Optional

import httpx

from backend.core.config import settings
from backend.services.adventure_library.format_probe import probe_format_versions
from backend.services.adventure_library.models import (
    BLUEPRINT_NAME,
    AdventureLibrary,
    LibraryEntry,
)
from backend.services.adventure_library.sources import LibrarySource, builtin_source
from backend.services.library_core.remote_index import (
    MAX_INDEX_BYTES,
    SUPPORTED_SCHEMA,
    LibraryError,
    RemoteIndexService,
    index_cache_file,
    index_text,
    parse_entries,
    url_at,
)

__all__ = [
    "INDEX_FILE",
    "MAX_INDEX_BYTES",
    "SUPPORTED_SCHEMA",
    "LibraryError",
    "LibraryService",
    "cache_path",
    "library_url",
    "parse_library",
]

INDEX_FILE = "library.json"
# Header probes are best effort; a slow repository must not hold up the catalog.
_PROBE_TIMEOUT = httpx.Timeout(5.0)

# Process-wide caches, one per source base URL; tests reset them through ``invalidate()``.
_CACHES: dict[str, dict[str, Any]] = {}


def library_url(*parts: str) -> str:
    """URL of ``parts`` in the built-in source (see :meth:`LibraryService.url`)."""
    return LibraryService().url(*parts)


def cache_path(base: Optional[str] = None) -> Path:
    """Disk copy of one source's index (default: the built-in source)."""
    builtin = settings.ADVENTURE_LIBRARY_URL.rstrip("/")
    return index_cache_file("adventure_library", base or builtin, builtin)


def parse_library(payload: Any) -> AdventureLibrary:
    """Validate a decoded ``library.json``; unknown schemas reject the whole document."""
    entries = parse_entries(payload, "adventures", LibraryEntry)
    return AdventureLibrary(
        schema=SUPPORTED_SCHEMA,
        name=index_text(payload, "name", 80),
        description=index_text(payload, "description", 500),
        adventures=entries,
    )


class LibraryService(RemoteIndexService[AdventureLibrary]):
    """The adventure index of one source (the built-in source when none is given)."""

    index_file: ClassVar[str] = INDEX_FILE
    caches: ClassVar[dict[str, dict[str, Any]]] = _CACHES

    def builtin(self) -> LibrarySource:
        return builtin_source()

    def parse(self, payload: Any) -> AdventureLibrary:
        return parse_library(payload)

    def cache_file(self) -> Path:
        return cache_path(self.base)

    @staticmethod
    def resolve_entry(library: AdventureLibrary, adventure_id: str) -> LibraryEntry | None:
        return next((entry for entry in library.adventures if entry.id == adventure_id), None)

    async def complete(
        self, index: AdventureLibrary, payload: dict[str, Any], commit: str | None
    ) -> AdventureLibrary:
        """Fills in missing ``format_version`` values from the file headers.

        The values are written into ``payload`` so the disk copy keeps them too.
        """
        targets = [
            (entry.id, url_at(self.base, commit, entry.slug, BLUEPRINT_NAME))
            for entry in index.adventures
            if not entry.format_version
        ]
        if not targets:
            return index
        async with self.client(_PROBE_TIMEOUT) as client:
            versions = await probe_format_versions(client, targets)
        if not versions:
            return index
        for raw in payload.get("adventures") or []:
            if isinstance(raw, dict) and raw.get("id") in versions:
                raw.setdefault("format_version", versions[raw["id"]])
        return parse_library(payload)
