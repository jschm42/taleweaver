"""Adventure library sources: where catalogs come from.

Two kinds of source, each addressed by a source id that callers pass instead of a URL:

- ``official``: the built-in source, ``settings.ADVENTURE_LIBRARY_URL``.
- ``server:<id>``: sources the admin adds in ``ServerSettings.library_settings``. Players see
  them but cannot change them. The admin also picks the default source and can hide the
  built-in one.

Every source serves the TaleWeaver library format (``docs/specs/adventure_library_format.md``).
Only the server configuration and admins set source URLs, so the sources are trusted. Their
origins are added to the portal's image CSP (``index_csp.py``) so covers load directly.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal, Optional
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.core.config import settings
from backend.core.content_rating import (
    AGE_RATINGS,
    DEFAULT_ALLOW_UNRATED,
    DEFAULT_MAX_AGE_RATING,
)

BUILTIN_SOURCE_ID = "official"
BUILTIN_SOURCE_NAME = "TaleWeaver Adventures"
SERVER_PREFIX = "server:"
MAX_SERVER_SOURCES = 20

SourceKind = Literal["builtin", "server"]

_LOCAL_ID = re.compile(r"^[a-z0-9]{1,32}$")
# An origin that may go into a CSP source list unquoted: https, a plain host name, a port.
_CSP_ORIGIN = re.compile(r"^https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$")
_GITHUB_HOST = "github.com"
_GITHUB_RAW_HOST = "raw.githubusercontent.com"
_DEFAULT_BRANCH = "main"


class SourceUrlError(ValueError):
    """A source URL is not usable (not https, credentials, ...)."""


def _github_raw_url(segments: list[str]) -> str:
    """``github.com/<owner>/<repo>[/tree/<ref>[/<path>]]`` as its raw-content base URL."""
    owner, repo = segments[0], segments[1].removesuffix(".git")
    rest = segments[2:]
    ref = rest[1] if len(rest) >= 2 and rest[0] == "tree" else _DEFAULT_BRANCH
    path = rest[2:] if len(rest) >= 2 and rest[0] == "tree" else []
    return "/".join([f"https://{_GITHUB_RAW_HOST}", owner, repo, ref, *path])


def normalize_source_url(raw: str) -> str:
    """Canonical base URL of a library: https, no credentials, query, fragment or trailing slash.

    A GitHub repository page (``https://github.com/<owner>/<repo>``, optionally
    ``/tree/<branch>``) becomes its ``raw.githubusercontent.com`` base URL, so admins can
    paste the address they see in the browser. Internal hosts (a LAN mirror) are allowed.
    """
    value = (raw or "").strip()
    parts = urlsplit(value)
    if parts.scheme != "https":
        raise SourceUrlError("The source URL must start with https://")
    if parts.username or parts.password:
        raise SourceUrlError("The source URL must not contain credentials")
    host = (parts.hostname or "").lower()
    if not host:
        raise SourceUrlError("The source URL has no host")
    segments = [segment for segment in parts.path.split("/") if segment]
    if any(segment in (".", "..") for segment in segments):
        raise SourceUrlError("The source URL must not contain '.' or '..' segments")
    if host == _GITHUB_HOST and len(segments) >= 2:
        return _github_raw_url(segments)
    netloc = host if parts.port is None else f"{host}:{parts.port}"
    return urlunsplit(("https", netloc, "/".join([""] + segments), "", ""))


class StoredSource(BaseModel):
    """A server source as stored (local id, without the ``server:`` prefix)."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=500)

    @field_validator("id")
    @classmethod
    def _id_is_plain(cls, value: str) -> str:
        if not _LOCAL_ID.match(value):
            raise ValueError("source ids are 1-32 lowercase letters or digits")
        return value

    @field_validator("name")
    @classmethod
    def _name_is_trimmed(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("the source name must not be blank")
        return cleaned


class LibrarySettings(BaseModel):
    """Admin settings for adventure sources (``ServerSettings.library_settings``)."""

    builtin_enabled: bool = True
    default_source_id: str = BUILTIN_SOURCE_ID
    sources: list[StoredSource] = Field(default_factory=list, max_length=MAX_SERVER_SOURCES)
    max_age_rating: int = DEFAULT_MAX_AGE_RATING
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED

    @field_validator("max_age_rating")
    @classmethod
    def _valid_max_age_rating(cls, value: int) -> int:
        if isinstance(value, bool) or value not in AGE_RATINGS:
            raise ValueError(f"max_age_rating must be one of {AGE_RATINGS}")
        return value


class LibrarySource(BaseModel):
    """One source a player can pick, resolved to its base URL."""

    id: str
    name: str
    url: str
    kind: SourceKind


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


def unique_ids(sources: list[StoredSource]) -> list[StoredSource]:
    """Drops later sources whose id is already taken."""
    seen: set[str] = set()
    result = []
    for source in sources:
        if source.id not in seen:
            seen.add(source.id)
            result.append(source)
    return result


def _server_sources(config: LibrarySettings) -> list[LibrarySource]:
    return [
        LibrarySource(id=f"{SERVER_PREFIX}{s.id}", name=s.name, url=s.url, kind="server")
        for s in config.sources
    ]


def available_sources(config: LibrarySettings) -> list[LibrarySource]:
    """Sources players can browse, in display order: built-in, then the server sources."""
    sources = [builtin_source()] if config.builtin_enabled else []
    return sources + _server_sources(config)


def default_source_id(config: LibrarySettings, sources: list[LibrarySource]) -> Optional[str]:
    """The admin's default when it is available, else the first source."""
    ids = [source.id for source in sources]
    if config.default_source_id in ids:
        return config.default_source_id
    return ids[0] if ids else None


def find_source(sources: list[LibrarySource], source_id: str) -> Optional[LibrarySource]:
    return next((source for source in sources if source.id == source_id), None)


def image_origin(url: str) -> Optional[str]:
    """``https://host[:port]`` of a source URL when it is safe to put into a CSP, else None.

    IPv6 literals and anything with characters outside a plain host name are left out; their
    covers then simply do not load.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        return None
    origin = f"https://{host}" if port is None else f"https://{host}:{port}"
    return origin if parts.scheme == "https" and _CSP_ORIGIN.match(origin) else None
