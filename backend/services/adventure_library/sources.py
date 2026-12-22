"""The adventure library's sources and admin settings.

The built-in source is ``settings.ADVENTURE_LIBRARY_URL``; everything that is not specific to
adventures lives in ``library_core/sources.py``. Every source serves the TaleWeaver library
format (``docs/specs/adventure_library_format.md``).
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import ValidationError, field_validator

from backend.core.config import settings
from backend.core.content_rating import (
    AGE_RATINGS,
    DEFAULT_ALLOW_UNRATED,
    DEFAULT_MAX_AGE_RATING,
)
from backend.services.library_core.sources import (
    BUILTIN_SOURCE_ID,
    MAX_SERVER_SOURCES,
    SERVER_PREFIX,
    LibrarySource,
    SourceSettings,
    SourceUrlError,
    StoredSource,
    browsable_sources,
    default_source_id,
    find_source,
    image_origin,
    normalize_source_url,
    unique_ids,
)

__all__ = [
    "BUILTIN_SOURCE_ID",
    "BUILTIN_SOURCE_NAME",
    "MAX_SERVER_SOURCES",
    "SERVER_PREFIX",
    "LibrarySettings",
    "LibrarySource",
    "SourceUrlError",
    "StoredSource",
    "available_sources",
    "builtin_source",
    "default_source_id",
    "find_source",
    "image_origin",
    "normalize_library_settings",
    "normalize_source_url",
    "unique_ids",
]

BUILTIN_SOURCE_NAME = "TaleWeaver Adventures"


class LibrarySettings(SourceSettings):
    """Admin settings for adventure sources (``ServerSettings.library_settings``).

    The age rating policy applies to the whole server, card packages included.
    """

    max_age_rating: int = DEFAULT_MAX_AGE_RATING
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED
    enforce_age_rating_everywhere: bool = False

    @field_validator("max_age_rating")
    @classmethod
    def _valid_max_age_rating(cls, value: int) -> int:
        if isinstance(value, bool) or value not in AGE_RATINGS:
            raise ValueError(f"max_age_rating must be one of {AGE_RATINGS}")
        return value


def builtin_source() -> LibrarySource:
    return LibrarySource(
        id=BUILTIN_SOURCE_ID,
        name=BUILTIN_SOURCE_NAME,
        url=settings.ADVENTURE_LIBRARY_URL.rstrip("/"),
        kind="builtin",
    )


def normalize_library_settings(raw: Optional[dict[str, Any]]) -> LibrarySettings:
    """Stored admin settings with defaults; an invalid payload falls back to the defaults."""
    try:
        return LibrarySettings.model_validate(dict(raw or {}))
    except ValidationError:
        return LibrarySettings()


def available_sources(config: LibrarySettings) -> list[LibrarySource]:
    """Adventure sources players can browse, in display order."""
    return browsable_sources(config, builtin_source())
