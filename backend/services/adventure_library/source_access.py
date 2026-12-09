"""Resolves the library sources of one player from the server and player settings.

Routes and MCP tools pass a source id from the client; only ids from
:func:`sources_for_user` resolve, so nobody can make the server fetch a URL they did not
store as their own source first (and player sources go through the SSRF guard).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import read_server_settings
from backend.models.user import User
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
class UserSources:
    """The admin settings plus the sources one player can browse."""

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


async def sources_for_user(db: AsyncSession, user: User) -> UserSources:
    config = await library_settings(db)
    sources = available_sources(config, user.game_settings)
    return UserSources(config, sources, default_source_id(config, sources))


async def sources_for_user_id(db: AsyncSession, user_id: str) -> UserSources:
    """Like :func:`sources_for_user`; an unknown user only gets the shared sources."""
    user = await db.get(User, user_id)
    config = await library_settings(db)
    sources = available_sources(config, user.game_settings if user else None)
    return UserSources(config, sources, default_source_id(config, sources))
