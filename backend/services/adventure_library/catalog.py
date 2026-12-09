"""Remote adventure index: fetch ``library.json`` from one library source.

Lookup order per source: in-memory cache -> network -> last good copy on disk. The disk copy
keeps the library dialog usable offline; without one, the caller gets :class:`LibraryError`.

A :class:`LibraryService` serves one :class:`~.sources.LibrarySource` (the built-in source
when none is given). Every URL is built from the source's stored base URL plus validated
index values; API callers name a source id, never a URL. Player sources are fetched through
:class:`~.url_guard.PublicOnlyTransport`, so they cannot reach the server's network (CWE-918).

Commit pinning: ``raw.githubusercontent.com`` caches every file for five minutes, so a
branch URL would serve the previous push for that long. When the base URL names a branch on
that host, each fetch first asks the GitHub API for the branch's commit and then reads
``library.json`` and every adventure file below that commit. A new commit is a new URL, so
the CDN cache never hides a push, and catalog and installs always read the same revision.
Without an answer from the API the branch URL is used as before.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urlsplit

import httpx
from pydantic import ValidationError

from backend.core.config import settings
from backend.services.adventure_library.format_probe import probe_format_versions
from backend.services.adventure_library.models import (
    BLUEPRINT_NAME,
    AdventureLibrary,
    LibraryEntry,
)
from backend.services.adventure_library.sources import LibrarySource, builtin_source
from backend.services.adventure_library.url_guard import PublicOnlyTransport

logger = logging.getLogger(__name__)

SUPPORTED_SCHEMA = 1
INDEX_FILE = "library.json"
# A library index lists metadata only; anything bigger is not an index.
MAX_INDEX_BYTES = 2 * 1024 * 1024
_FETCH_TIMEOUT = httpx.Timeout(15.0)
# Header probes are best effort; a slow repository must not hold up the catalog.
_PROBE_TIMEOUT = httpx.Timeout(5.0)
# A stale copy is retried soon, so an app coming back online sees the live index.
_STALE_TTL_SECONDS = 60.0
# Commit lookups are best effort; without an answer the branch URL is used.
_COMMIT_TIMEOUT = httpx.Timeout(5.0)
_GITHUB_RAW_HOST = "raw.githubusercontent.com"
_GITHUB_API = "https://api.github.com"
_COMMIT_SHA = re.compile(r"^[0-9a-f]{40}$")

# Process-wide caches, one per source base URL; tests reset them through ``invalidate()``.
# ``commit`` is the revision the cached index was read from (None: the configured ref).
_CACHES: dict[str, dict[str, Any]] = {}


class LibraryError(Exception):
    """The index or an adventure file could not be fetched or is invalid."""


def _empty_cache() -> dict[str, Any]:
    return {"library": None, "timestamp": 0.0, "ttl": 0.0, "stale": False, "commit": None}


def checked_base(url: str) -> str:
    """``url`` without a trailing slash; only ``https`` is accepted.

    The source content is the integrity anchor, so the transport must not be tamperable.
    """
    base = url.rstrip("/")
    if urlsplit(base).scheme != "https":
        raise LibraryError("adventure library URLs must use https")
    return base


def github_location(base: str) -> tuple[str, str, str] | None:
    """``(owner, repo, ref)`` of a ``raw.githubusercontent.com/<owner>/<repo>/<ref>`` URL."""
    parts = urlsplit(base)
    segments = [segment for segment in parts.path.split("/") if segment]
    if parts.netloc != _GITHUB_RAW_HOST or len(segments) != 3:
        return None
    owner, repo, ref = segments
    return owner, repo, ref


def _url_at(base: str, commit: str | None, *parts: str) -> str:
    """URL of ``parts`` below ``base`` at ``commit``, or at the configured ref without one."""
    if commit and _COMMIT_SHA.match(commit) and github_location(base):
        base = f"{base.rsplit('/', 1)[0]}/{commit}"
    return "/".join([base, *(quote(part, safe="/") for part in parts)])


def library_url(*parts: str) -> str:
    """URL of ``parts`` in the built-in source (see :meth:`LibraryService.url`)."""
    return LibraryService().url(*parts)


def cache_path(base: Optional[str] = None) -> Path:
    """Disk copy of one source's index; resolved per call so a patched ``DATA_DIR`` counts.

    The built-in source keeps the original file name; other sources get one per URL.
    """
    folder = Path(settings.DATA_DIR) / "adventure_library"
    builtin = settings.ADVENTURE_LIBRARY_URL.rstrip("/")
    if base is None or base == builtin:
        return folder / "library_cache.json"
    digest = hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
    return folder / f"library_cache_{digest}.json"


def _parse_entry(raw: Any) -> LibraryEntry | None:
    """Validate one entry; a broken entry is logged and skipped, never fatal."""
    try:
        return LibraryEntry.model_validate(raw)
    except ValidationError as exc:
        label = raw.get("slug") if isinstance(raw, dict) else repr(raw)[:40]
        logger.warning("Skipping library entry %r: %s", label, exc.errors()[0]["msg"])
        return None


def _text(payload: dict[str, Any], key: str, limit: int) -> str:
    value = payload.get(key)
    return value.strip()[:limit] if isinstance(value, str) else ""


def parse_library(payload: Any) -> AdventureLibrary:
    """Validate a decoded ``library.json``; unknown schemas reject the whole document."""
    if not isinstance(payload, dict):
        raise LibraryError("library index is not a JSON object")
    if payload.get("schema") != SUPPORTED_SCHEMA:
        raise LibraryError(f"unsupported library schema {payload.get('schema')!r}")
    raw_entries = payload.get("adventures")
    if not isinstance(raw_entries, list):
        raise LibraryError("'adventures' is missing or not a list")
    unique: dict[str, LibraryEntry] = {}
    for entry in filter(None, map(_parse_entry, raw_entries)):
        unique.setdefault(entry.id, entry)
    return AdventureLibrary(
        schema=SUPPORTED_SCHEMA,
        name=_text(payload, "name", 80),
        description=_text(payload, "description", 500),
        adventures=list(unique.values()),
    )


def _read_disk_copy(base: str) -> AdventureLibrary | None:
    try:
        return parse_library(json.loads(cache_path(base).read_text(encoding="utf-8")))
    except (OSError, ValueError, LibraryError) as exc:
        logger.debug("No usable disk copy of the adventure library: %s", exc)
        return None


def _write_disk_copy(base: str, payload: dict[str, Any]) -> None:
    """Persist atomically; a failure only disables the offline fallback."""
    path = cache_path(base)
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp_path, path)
    except OSError as exc:
        logger.warning("Could not write adventure library cache %s: %s", path, exc)


async def _read_limited(response: httpx.Response, limit: int) -> bytes:
    """The streamed body of ``response``; raises :class:`LibraryError` past ``limit`` bytes."""
    body = b""
    async for chunk in response.aiter_bytes():
        body += chunk
        if len(body) > limit:
            raise LibraryError(f"response exceeds {limit} bytes")
    return body


class LibraryService:
    """Facade over the cache layers of one source. The HTTP client is injectable for tests."""

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        source: LibrarySource | None = None,
    ) -> None:
        self._http_client = http_client
        self._source = source

    @property
    def source(self) -> LibrarySource:
        """The served source; the built-in one is read per call so patched settings count."""
        return self._source or builtin_source()

    @property
    def base(self) -> str:
        return checked_base(self.source.url)

    def _cache(self) -> dict[str, Any]:
        return _CACHES.setdefault(self.source.url.rstrip("/"), _empty_cache())

    def url(self, *parts: str) -> str:
        """Percent-encoded URL of ``parts`` in the revision the cached index was read from.

        Installs and cover images therefore always match the catalog the user is looking at.
        """
        return _url_at(self.base, self._cache()["commit"], *parts)

    @asynccontextmanager
    async def client(self, timeout: httpx.Timeout) -> AsyncIterator[httpx.AsyncClient]:
        """The injected client, else a new one; player sources only reach public hosts."""
        if self._http_client is not None:
            yield self._http_client
            return
        transport = None if self.source.trusted else PublicOnlyTransport()
        async with httpx.AsyncClient(
            timeout=timeout, transport=transport, follow_redirects=False
        ) as client:
            yield client

    async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
        """Return the current index; raises :class:`LibraryError` only without any copy."""
        cache = self._cache()
        cached = cache["library"]
        age = time.monotonic() - cache["timestamp"]
        if cached is not None and not force_refresh and age < cache["ttl"]:
            return cached
        try:
            library, commit = await self._fetch()
            return self._remember(library, settings.ADVENTURE_LIBRARY_TTL, False, commit)
        except LibraryError as exc:
            fallback = _read_disk_copy(self.base)
            if fallback is None:
                raise
            logger.warning("Using the cached adventure library of %s: %s", self.source.id, exc)
            return self._remember(fallback, _STALE_TTL_SECONDS, True)

    def _remember(
        self, library: AdventureLibrary, ttl: float, stale: bool, commit: str | None = None
    ) -> AdventureLibrary:
        self._cache().update(
            library=library, timestamp=time.monotonic(), ttl=ttl, stale=stale, commit=commit
        )
        return library

    def peek_library(self) -> AdventureLibrary | None:
        """The last known index without any network request (memory, else the disk copy).

        Used where a remote fetch must not delay the response, e.g. the update badges of
        the "My Adventures" list. ``None`` when the library was never loaded.
        """
        cached = self._cache()["library"]
        if cached is not None:
            return cached
        try:
            return _read_disk_copy(self.base)
        except LibraryError:
            return None

    def is_stale(self) -> bool:
        """True when the last index served came from the disk copy."""
        return bool(self._cache()["stale"])

    def invalidate(self) -> None:
        self._cache().update(_empty_cache())

    @staticmethod
    def resolve_entry(library: AdventureLibrary, adventure_id: str) -> LibraryEntry | None:
        return next((entry for entry in library.adventures if entry.id == adventure_id), None)

    async def _get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        timeout: httpx.Timeout = _FETCH_TIMEOUT,
        limit: int = MAX_INDEX_BYTES,
    ) -> tuple[int, bytes, str]:
        """Status, body and content type of ``url``; past ``limit`` bytes it raises."""
        async with (
            self.client(timeout) as client,
            client.stream("GET", url, headers=headers, follow_redirects=False) as response,
        ):
            body = await _read_limited(response, limit)
            content_type = response.headers.get("content-type", "")
            return response.status_code, body, content_type.split(";", 1)[0].strip().lower()

    async def fetch_asset(self, *parts: str, limit: int) -> tuple[bytes, str]:
        """Body and content type of one file of the source (e.g. a cover image).

        Raises :class:`LibraryError` on any failure or past ``limit`` bytes.
        """
        try:
            status, body, content_type = await self._get(self.url(*parts), limit=limit)
        except httpx.HTTPError as exc:
            raise LibraryError(f"request failed: {exc.__class__.__name__}") from exc
        if status != httpx.codes.OK:
            raise LibraryError(f"unexpected HTTP status {status}")
        return body, content_type

    async def _resolve_commit(self) -> str | None:
        """Current commit of the configured GitHub branch; None when unknown or not needed."""
        location = github_location(self.base)
        if location is None or _COMMIT_SHA.match(location[2]):
            return None
        owner, repo, ref = (quote(segment, safe="") for segment in location)
        url = f"{_GITHUB_API}/repos/{owner}/{repo}/commits/{ref}"
        try:
            status, body, _ = await self._get(
                url,
                headers={"Accept": "application/vnd.github.sha"},
                timeout=_COMMIT_TIMEOUT,
                limit=1024,
            )
        except (httpx.HTTPError, LibraryError) as exc:
            logger.debug("Commit lookup failed: %s", exc.__class__.__name__)
            return None
        sha = body.decode("ascii", "replace").strip() if status == httpx.codes.OK else ""
        if not _COMMIT_SHA.match(sha):
            # Typically the unauthenticated rate limit (60/h); the branch URL still works.
            logger.info("Commit lookup returned HTTP %s; using the branch URL", status)
            return None
        return sha

    async def _fetch(self) -> tuple[AdventureLibrary, str | None]:
        commit = await self._resolve_commit()
        url = _url_at(self.base, commit, INDEX_FILE)
        try:
            status, body, _ = await self._get(url)
        except httpx.HTTPError as exc:
            raise LibraryError(f"request failed: {exc.__class__.__name__}") from exc
        if status != httpx.codes.OK:
            raise LibraryError(f"unexpected HTTP status {status}")
        try:
            payload = json.loads(body)
        except ValueError as exc:
            raise LibraryError("library index is not valid JSON") from exc
        library = await self._with_format_versions(parse_library(payload), payload, commit)
        _write_disk_copy(self.base, payload)
        return library, commit

    async def _with_format_versions(
        self, library: AdventureLibrary, payload: dict[str, Any], commit: str | None
    ) -> AdventureLibrary:
        """Fills in missing ``format_version`` values from the file headers.

        The values are written into ``payload`` so the disk copy keeps them too.
        """
        targets = [
            (entry.id, _url_at(self.base, commit, entry.slug, BLUEPRINT_NAME))
            for entry in library.adventures
            if not entry.format_version
        ]
        if not targets:
            return library
        async with self.client(_PROBE_TIMEOUT) as client:
            versions = await probe_format_versions(client, targets)
        if not versions:
            return library
        for raw in payload.get("adventures") or []:
            if isinstance(raw, dict) and raw.get("id") in versions:
                raw.setdefault("format_version", versions[raw["id"]])
        return parse_library(payload)
