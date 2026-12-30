"""The trailer of an adventure: a link to a YouTube video, shown on its card in the portal.

Only YouTube video addresses are accepted, because the link travels with shared adventure
packages and players open it with one click. Every accepted form (watch page, short link, Shorts,
live, embed) is stored as the plain watch address, without playlist or tracking parameters.
"""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit

TRAILER_URL_MAX_LENGTH = 500

_WATCH_URL = "https://www.youtube.com/watch?v={video_id}"
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_SHORT_HOST = "youtu.be"
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "www.youtube-nocookie.com"}
_VIDEO_PATHS = {"shorts", "live", "embed"}


def _video_id_candidate(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        return ""
    host = (parts.hostname or "").lower()
    segments = [segment for segment in parts.path.split("/") if segment]
    if host == _SHORT_HOST:
        return segments[0] if segments else ""
    if host not in _YOUTUBE_HOSTS or not segments:
        return ""
    if segments[0] == "watch":
        return parse_qs(parts.query).get("v", [""])[0]
    if segments[0] in _VIDEO_PATHS and len(segments) > 1:
        return segments[1]
    return ""


def normalize_trailer_url(value: Any) -> Optional[str]:
    """The watch address of a YouTube link; None for anything else."""
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > TRAILER_URL_MAX_LENGTH:
        return None
    try:
        candidate = _video_id_candidate(text)
    except ValueError:  # e.g. a malformed IPv6 host
        return None
    return _WATCH_URL.format(video_id=candidate) if _VIDEO_ID.fullmatch(candidate) else None


def require_trailer_url(value: Any) -> Optional[str]:
    """Editor input: empty removes the trailer, anything but a YouTube video is an error."""
    if value is None or not str(value).strip():
        return None
    normalized = normalize_trailer_url(value)
    if normalized is None:
        raise ValueError("trailer_url must be a link to a YouTube video")
    return normalized
