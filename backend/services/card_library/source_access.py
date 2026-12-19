"""Resolves the card sources from the server settings.

Clients pass a source id; only ids from :func:`load_card_sources` resolve, so nobody can make
the server fetch a URL the admin did not configure. The age rating policy is the server's, the
same one adventures use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.content_rating import is_age_rating_allowed, read_age_rating_policy
from backend.core.global_settings import read_server_settings
from backend.engine.cards.feature import is_talewyrd_enabled
from backend.services.card_library.catalog import CardLibraryService, builtin_source
from backend.services.library_core.image_csp import source_origins
from backend.services.library_core.sources import (
    LibrarySource,
    SourceSettings,
    browsable_sources,
    default_source_id,
    find_source,
)


@dataclass(frozen=True)
class CardSources:
    """The sources players can browse, and the age rating policy."""

    sources: list[LibrarySource]
    default_id: Optional[str]
    max_age_rating: int
    allow_unrated: bool

    def service(self, source_id: str) -> Optional[CardLibraryService]:
        """The service of ``source_id`` (the default when empty); None when unknown."""
        wanted = source_id or self.default_id
        source = find_source(self.sources, wanted) if wanted else None
        return CardLibraryService(source=source) if source else None

    def allows(self, age_rating: Optional[int]) -> bool:
        return is_age_rating_allowed(
            age_rating, max_age_rating=self.max_age_rating, allow_unrated=self.allow_unrated
        )


def normalize_card_settings(raw: Optional[dict[str, Any]]) -> SourceSettings:
    """Stored admin settings with defaults; an invalid payload falls back to the defaults."""
    try:
        return SourceSettings.model_validate(dict(raw or {}))
    except ValidationError:
        return SourceSettings()


async def load_card_sources(db: AsyncSession) -> CardSources:
    server = await read_server_settings(db)
    config = normalize_card_settings(server.card_library_settings)
    sources = browsable_sources(config, builtin_source())
    max_age_rating, allow_unrated = read_age_rating_policy(server.library_settings)
    return CardSources(sources, default_source_id(config, sources), max_age_rating, allow_unrated)


async def card_image_origins(db: AsyncSession) -> list[str]:
    """Origins the portal's image CSP must allow; none while Talewyrd is switched off."""
    server = await read_server_settings(db)
    if not is_talewyrd_enabled(server.game_settings):
        return []
    config = normalize_card_settings(server.card_library_settings)
    return source_origins(browsable_sources(config, builtin_source()))
