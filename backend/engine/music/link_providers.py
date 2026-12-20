"""Song links of music providers: a page URL the player pastes becomes a playable audio URL.

The browser can only play audio files and streams, not a provider's song page. A provider
module recognizes its page links and looks up the audio file once, when the track is saved;
the track then keeps both: ``source_url`` (the page, shown and linked) and ``url`` (the file,
played). Requests only ever go to the provider's own fixed host, never to a URL the player
chose, so the look-up cannot be pointed at internal addresses.

Providers: Suno (``suno.com/s/<code>`` share links, ``suno.com/song/<id>`` song pages and
``cdn*.suno.ai/<id>.mp3`` files). More providers register in ``PROVIDERS``.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from typing import Optional, Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from backend.engine.music.catalog import MusicInputError

logger = logging.getLogger(__name__)

_FETCH_TIMEOUT_SECONDS = 8.0
_MAX_PAGE_BYTES = 1_500_000
_USER_AGENT = "Mozilla/5.0 (compatible; TaleWeaver music link check)"


@dataclass(frozen=True)
class ResolvedLink:
    """A provider link turned into what the browser plays."""

    provider: str
    audio_url: str
    source_url: str
    title: Optional[str] = None


@dataclass(frozen=True)
class FetchedPage:
    status: int
    location: Optional[str]
    body: str


class LinkProvider(Protocol):
    id: str
    label: str

    def matches(self, url: str) -> bool: ...

    async def resolve(self, url: str) -> ResolvedLink: ...


async def fetch_page(url: str) -> FetchedPage:
    """GET ``url`` without following redirects; at most ``_MAX_PAGE_BYTES`` of the body."""
    async with (
        httpx.AsyncClient(
            timeout=_FETCH_TIMEOUT_SECONDS,
            follow_redirects=False,
            headers={"User-Agent": _USER_AGENT, "Accept": "text/html"},
        ) as client,
        client.stream("GET", url) as response,
    ):
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            chunks.append(chunk)
            size += len(chunk)
            if size >= _MAX_PAGE_BYTES:
                break
        body = b"".join(chunks).decode("utf-8", errors="replace")
        return FetchedPage(response.status_code, response.headers.get("location"), body)


_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_SUNO_PAGE_HOSTS = {"suno.com", "www.suno.com", "app.suno.ai", "suno.ai"}
_SUNO_CDN_HOST = re.compile(r"^cdn\d?\.suno\.ai$")
_SUNO_SONG_PATH = re.compile(rf"^/(?:song|embed)/({_UUID})/?$")
_SUNO_SHARE_PATH = re.compile(r"^/s/([A-Za-z0-9_-]{4,40})/?$")
_SUNO_CDN_PATH = re.compile(rf"^/({_UUID})\.mp3$")
_SUNO_ID_IN_PAGE = (
    re.compile(rf"cdn\d?\.suno\.ai/({_UUID})\.mp3"),
    re.compile(rf"/song/({_UUID})"),
)
_OG_TITLE = re.compile(
    r"""<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']{1,300})["']""", re.I
)
_TITLE_SUFFIX = re.compile(r"\s*[|\-–]\s*Suno\s*$", re.I)


class SunoLinks:
    """Suno song pages and share links (https://suno.com/s/...)."""

    id = "suno"
    label = "Suno"

    def matches(self, url: str) -> bool:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme != "https":
            return False
        if host in _SUNO_PAGE_HOSTS:
            return bool(_SUNO_SONG_PATH.match(parts.path) or _SUNO_SHARE_PATH.match(parts.path))
        return bool(_SUNO_CDN_HOST.match(host) and _SUNO_CDN_PATH.match(parts.path))

    async def resolve(self, url: str) -> ResolvedLink:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if _SUNO_CDN_HOST.match(host):
            return self._result(_match_id(_SUNO_CDN_PATH, parts.path), None)
        song = _SUNO_SONG_PATH.match(parts.path)
        if song:
            title = await self._title_of(f"https://suno.com/song/{song.group(1).lower()}")
            return self._result(song.group(1), title)
        share = _SUNO_SHARE_PATH.match(parts.path)
        if not share:
            raise MusicInputError("This is not a Suno song link.")
        song_id, title = await self._follow_share(share.group(1))
        return self._result(song_id, title)

    @staticmethod
    def _result(song_id: str, title: Optional[str]) -> ResolvedLink:
        song_id = song_id.lower()
        return ResolvedLink(
            provider="suno",
            audio_url=f"https://cdn1.suno.ai/{song_id}.mp3",
            source_url=f"https://suno.com/song/{song_id}",
            title=title,
        )

    async def _follow_share(self, code: str) -> tuple[str, Optional[str]]:
        """The song id behind a share code: from the redirect, else from the page itself."""
        try:
            page = await fetch_page(f"https://suno.com/s/{code}")
        except httpx.HTTPError as error:
            logger.info("Suno share link look-up failed: %s", error)
            raise MusicInputError("Suno could not be reached. Try again later.") from error
        target = urljoin("https://suno.com/", page.location or "")
        song = _SUNO_SONG_PATH.match(urlsplit(target).path) if page.location else None
        if song:
            return song.group(1), await self._title_of(f"https://suno.com/song/{song.group(1)}")
        song_id = _id_in_page(page.body) if page.status == 200 else None
        if not song_id:
            raise MusicInputError("This Suno link leads to no song. Is the song public?")
        return song_id, _page_title(page.body)

    @staticmethod
    async def _title_of(song_page: str) -> Optional[str]:
        """The song's title from its page; None when Suno does not answer (it is optional)."""
        try:
            page = await fetch_page(song_page)
        except httpx.HTTPError as error:
            logger.info("Suno song page look-up failed: %s", error)
            return None
        return _page_title(page.body) if page.status == 200 else None


def _match_id(pattern: re.Pattern[str], path: str) -> str:
    match = pattern.match(path)
    if not match:
        raise MusicInputError("This is not a Suno song link.")
    return match.group(1)


def _id_in_page(body: str) -> Optional[str]:
    for pattern in _SUNO_ID_IN_PAGE:
        match = pattern.search(body)
        if match:
            return match.group(1)
    return None


def _page_title(body: str) -> Optional[str]:
    match = _OG_TITLE.search(body)
    if not match:
        return None
    title = _TITLE_SUFFIX.sub("", html.unescape(match.group(1))).strip()
    return title[:120] or None


PROVIDERS: tuple[LinkProvider, ...] = (SunoLinks(),)


def provider_for(url: str) -> Optional[LinkProvider]:
    """The provider whose song links ``url`` is, or None for a plain audio/stream URL."""
    return next((provider for provider in PROVIDERS if provider.matches(url)), None)


def provider_catalog() -> list[dict[str, str]]:
    """The providers for the client's hints: ``[{id, label}]``."""
    return [{"id": provider.id, "label": provider.label} for provider in PROVIDERS]
