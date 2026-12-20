"""Situations, playback modes, limits and the normalization of profiles and track input.

The server stores the player's tracks, playlists and profiles; the client decides which
situation is current (exploring, a fight, ...) and plays the playlist chosen for it. The server
never fetches a stream URL itself: the browser plays it directly. The only outgoing requests are
the look-ups of song pages of known providers (``link_providers``), on fixed hosts.
"""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urlsplit

# Situations the client recognizes from state it already has. Later phases add more
# (cutscene, victory, game_over, scene moods); unknown keys are dropped on save.
SITUATIONS: tuple[str, ...] = ("explore", "combat")

# How the player's music relates to the adventure's own music:
# "adventure": only the adventure's music; "fill": own music where the adventure has none
# (default); "own": own music wins, except tracks a script starts on purpose (tw.audio).
MODES: tuple[str, ...] = ("adventure", "fill", "own")
DEFAULT_MODE = "fill"

MAX_TRACKS = 500
MAX_PROFILES = 20
MAX_PLAYLISTS = 50
MAX_TRACKS_PER_PLAYLIST = 200
MAX_URL_CHARS = 2000
MAX_TITLE_CHARS = 120
MAX_PROFILE_NAME_CHARS = 60
MAX_PLAYLIST_NAME_CHARS = 80
MAX_DESCRIPTION_CHARS = 1000

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f\s]")
_CREDENTIAL_PARAMS = re.compile(
    r"(?i)([?&](?:p|t|s|u|token|api_key|apikey|password|pass|auth|key)=)[^&#]*"
)


class MusicInputError(ValueError):
    """A track or profile the player sent cannot be stored; the message is user-safe."""


def check_track_url(raw: Any, missing_message: str = "A track needs a URL.") -> str:
    """Return the URL when the browser may play or open it, else raise ``MusicInputError``.

    Only ``https://`` is accepted: a TaleWeaver page served over HTTPS would block plain
    HTTP audio as mixed content anyway. ``http://localhost`` stays allowed for local setups.
    """
    url = str(raw or "").strip()
    if not url:
        raise MusicInputError(missing_message)
    if len(url) > MAX_URL_CHARS:
        raise MusicInputError(f"The URL is longer than {MAX_URL_CHARS} characters.")
    if _CONTROL_CHARS.search(url):
        raise MusicInputError("The URL contains spaces or control characters.")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host:
        raise MusicInputError("The URL has no host.")
    if parts.scheme == "https" or (parts.scheme == "http" and host in _LOCAL_HOSTS):
        return url
    raise MusicInputError("Only https:// URLs can be played (http:// only for localhost).")


def mask_track_url(url: Optional[str]) -> str:
    """The URL without user info and credential-like query values, for logs and exports."""
    text = str(url or "")
    parts = urlsplit(text)
    if parts.username or parts.password:
        text = text.replace(f"{parts.netloc.split('@', 1)[0]}@", "***@", 1)
    return _CREDENTIAL_PARAMS.sub(r"\1***", text)


def clean_text(raw: Any, limit: int, required_message: Optional[str] = None) -> Optional[str]:
    """Trimmed text clipped to ``limit``; empty becomes None or raises when required."""
    text = " ".join(str(raw or "").split())[:limit]
    if text:
        return text
    if required_message:
        raise MusicInputError(required_message)
    return None


def check_link_url(raw: Any) -> Optional[str]:
    """An optional page link (a playlist's artist profile, ...): empty becomes None."""
    if not str(raw or "").strip():
        return None
    return check_track_url(raw)


def normalize_situations(raw: Any, known_playlist_ids: set[str]) -> dict[str, str]:
    """Keep known situations that name a known playlist: ``{situation: playlist id}``."""
    source = raw if isinstance(raw, dict) else {}
    result: dict[str, str] = {}
    for situation in SITUATIONS:
        playlist_id = source.get(situation)
        if isinstance(playlist_id, str) and playlist_id in known_playlist_ids:
            result[situation] = playlist_id
    return result


def normalize_track_ids(raw: Any, known_track_ids: set[str]) -> list[str]:
    """Known track ids in order, without duplicates, at most ``MAX_TRACKS_PER_PLAYLIST``."""
    ids = raw if isinstance(raw, list) else []
    kept = dict.fromkeys(str(i) for i in ids if str(i) in known_track_ids)
    return list(kept)[:MAX_TRACKS_PER_PLAYLIST]


def normalize_mode(raw: Any) -> str:
    return raw if raw in MODES else DEFAULT_MODE
