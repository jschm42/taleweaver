"""Adventure library sources: where catalogs come from and who may change them.

Three kinds of source, each addressed by a source id that callers pass instead of a URL:

- ``official``: the built-in source, ``settings.ADVENTURE_LIBRARY_URL``.
- ``server:<id>``: sources the admin adds in ``ServerSettings.library_settings``. Players see
  them but cannot change them. The admin also picks the default source, can hide the
  built-in one and can allow or forbid player sources.
- ``user:<id>``: sources a player adds for themself (``User.game_settings["library_sources"]``).

Every source serves the TaleWeaver library format (``docs/specs/adventure_library_format.md``).
Player sources are untrusted: the catalog fetches them through a transport that refuses
private and loopback addresses (``url_guard.py``).
"""

from __future__ import annotations

import ipaddress
import re
import uuid
from typing import Any, Literal, Optional
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.core.config import settings
from backend.core.tts_preferences import LIBRARY_SOURCES_KEY

BUILTIN_SOURCE_ID = "official"
BUILTIN_SOURCE_NAME = "TaleWeaver Adventures"
SERVER_PREFIX = "server:"
USER_PREFIX = "user:"
USER_SOURCES_KEY = LIBRARY_SOURCES_KEY
MAX_SERVER_SOURCES = 20
MAX_USER_SOURCES = 10

SourceKind = Literal["builtin", "server", "user"]

_LOCAL_ID = re.compile(r"^[a-z0-9]{1,32}$")
_GITHUB_HOST = "github.com"
_GITHUB_RAW_HOST = "raw.githubusercontent.com"
_DEFAULT_BRANCH = "main"


class SourceUrlError(ValueError):
    """A source URL is not usable (not https, credentials, a local host, ...)."""


def _github_raw_url(segments: list[str]) -> str:
    """``github.com/<owner>/<repo>[/tree/<ref>[/<path>]]`` as its raw-content base URL."""
    owner, repo = segments[0], segments[1].removesuffix(".git")
    rest = segments[2:]
    ref = rest[1] if len(rest) >= 2 and rest[0] == "tree" else _DEFAULT_BRANCH
    path = rest[2:] if len(rest) >= 2 and rest[0] == "tree" else []
    return "/".join([f"https://{_GITHUB_RAW_HOST}", owner, repo, ref, *path])


def _is_local_host(host: str) -> bool:
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def normalize_source_url(raw: str, *, allow_local: bool = False) -> str:
    """Canonical base URL of a library: https, no credentials, query, fragment or trailing slash.

    A GitHub repository page (``https://github.com/<owner>/<repo>``, optionally
    ``/tree/<branch>``) becomes its ``raw.githubusercontent.com`` base URL, so players can
    paste the address they see in the browser. ``allow_local`` is for admin sources only.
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
    if not allow_local and _is_local_host(host):
        raise SourceUrlError("Local and private addresses are not allowed")
    segments = [segment for segment in parts.path.split("/") if segment]
    if any(segment in (".", "..") for segment in segments):
        raise SourceUrlError("The source URL must not contain '.' or '..' segments")
    if host == _GITHUB_HOST and len(segments) >= 2:
        return _github_raw_url(segments)
    netloc = host if parts.port is None else f"{host}:{parts.port}"
    return urlunsplit(("https", netloc, "/".join([""] + segments), "", ""))


class StoredSource(BaseModel):
    """A server or player source as stored (local id, without the kind prefix)."""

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
    allow_user_sources: bool = True
    sources: list[StoredSource] = Field(default_factory=list, max_length=MAX_SERVER_SOURCES)


class LibrarySource(BaseModel):
    """One source a player can pick, resolved to its base URL."""

    id: str
    name: str
    url: str
    kind: SourceKind

    @property
    def trusted(self) -> bool:
        """Built-in and admin sources may reach any host; player sources only public ones."""
        return self.kind != "user"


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


def stored_user_sources(game_settings: Optional[dict[str, Any]]) -> list[StoredSource]:
    """The player's own sources; broken entries are skipped."""
    raw = (game_settings or {}).get(USER_SOURCES_KEY)
    sources = []
    for item in raw if isinstance(raw, list) else []:
        try:
            sources.append(StoredSource.model_validate(item))
        except ValidationError:
            continue
    return unique_ids(sources)[:MAX_USER_SOURCES]


def _server_sources(config: LibrarySettings) -> list[LibrarySource]:
    return [
        LibrarySource(id=f"{SERVER_PREFIX}{s.id}", name=s.name, url=s.url, kind="server")
        for s in config.sources
    ]


def _user_sources(game_settings: Optional[dict[str, Any]]) -> list[LibrarySource]:
    return [
        LibrarySource(id=f"{USER_PREFIX}{s.id}", name=s.name, url=s.url, kind="user")
        for s in stored_user_sources(game_settings)
    ]


def available_sources(
    config: LibrarySettings, game_settings: Optional[dict[str, Any]]
) -> list[LibrarySource]:
    """Sources one player can browse, in display order: built-in, server, own."""
    sources = [builtin_source()] if config.builtin_enabled else []
    sources += _server_sources(config)
    if config.allow_user_sources:
        sources += _user_sources(game_settings)
    return sources


def default_source_id(config: LibrarySettings, sources: list[LibrarySource]) -> Optional[str]:
    """The admin's default when it is available, else the first shared source."""
    ids = [source.id for source in sources]
    if config.default_source_id in ids:
        return config.default_source_id
    shared = [source.id for source in sources if source.kind != "user"]
    return (shared or ids or [None])[0]


def find_source(sources: list[LibrarySource], source_id: str) -> Optional[LibrarySource]:
    return next((source for source in sources if source.id == source_id), None)
