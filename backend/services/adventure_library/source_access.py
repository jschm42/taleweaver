"""Resolves the library sources from the server settings.

Routes and MCP tools pass a source id from the client; only ids from
:func:`load_sources` resolve, so nobody can make the server fetch a URL the admin did not
configure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import read_server_settings
from backend.services.adventure_library.catalog import LibraryService
from backend.services.adventure_library.sources import (
    LibrarySettings,
    LibrarySource,
    available_sources,
    default_source_id,
    find_source,
    normalize_library_settings,
)


@dataclass(frozen=True)
class Sources:
    """The admin settings plus the sources players can browse."""

    config: LibrarySettings
    sources: list[LibrarySource]
    default_id: Optional[str]

    def services(self, http_client: httpx.AsyncClient | None = None) -> list[LibraryService]:
        return [LibraryService(http_client, source) for source in self.sources]

    def service(self, source_id: Optional[str]) -> Optional[LibraryService]:
        """The service of ``source_id`` (the default when empty); None when unknown."""
        wanted = source_id or self.default_id
        source = find_source(self.sources, wanted) if wanted else None
        return LibraryService(source=source) if source else None


async def library_settings(db: AsyncSession) -> LibrarySettings:
    server = await read_server_settings(db)
    return normalize_library_settings(server.library_settings)


async def load_sources(db: AsyncSession) -> Sources:
    config = await library_settings(db)
    sources = available_sources(config)
    return Sources(config, sources, default_source_id(config, sources))
