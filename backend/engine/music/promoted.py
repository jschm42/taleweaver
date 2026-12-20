"""Promoted playlists: shipped with TaleWeaver in ``promoted_playlists.json``.

Every player sees them in "My music" and can choose them, but nobody can change or delete
them. At server start (``main.lifespan``) the file is imported into the database: playlists
and tracks without ``user_id`` and with a ``promoted_key``. Rows the file no longer names are
removed. Song page links (e.g. Suno share links) are looked up once; a track whose look-up
failed is left out until the next start tries again.

File format (docs/specs/player_music.md)::

    {"playlists": [{"key": "fantasy", "name": "...", "description": "...",
                    "link_url": "https://suno.com/@artist", "shuffle": true,
                    "tracks": [{"title": "...", "artist": "...",
                                "url": "https://suno.com/s/..."}]}]}
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.music.catalog import (
    MAX_TITLE_CHARS,
    MusicInputError,
    check_link_url,
    check_track_url,
    clean_text,
)
from backend.engine.music.link_providers import provider_for
from backend.engine.music.playlists import clean_description
from backend.models.user_music import UserMusicPlaylist, UserMusicTrack

logger = logging.getLogger(__name__)

PROMOTED_FILE = os.path.join(os.path.dirname(__file__), "promoted_playlists.json")
_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def load_promoted_file(path: Optional[str] = None) -> list[dict[str, Any]]:
    """The playlists of the file with a valid ``key`` and ``name``; [] when it is missing."""
    try:
        with open(path or PROMOTED_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        logger.warning("Promoted playlists file unreadable: %s", error)
        return []
    entries = data.get("playlists") if isinstance(data, dict) else None
    result: list[dict[str, Any]] = []
    for entry in entries if isinstance(entries, list) else []:
        key = str(entry.get("key") or "") if isinstance(entry, dict) else ""
        if not _KEY.match(key) or not str(entry.get("name") or "").strip():
            logger.warning("Promoted playlist skipped (needs key and name): %r", entry)
            continue
        result.append(entry)
    return result


def _track_key(playlist_key: str, url: str) -> str:
    return f"{playlist_key}/{hashlib.sha256(url.encode()).hexdigest()[:24]}"


async def _resolve_track(track: UserMusicTrack, entry: dict[str, Any]) -> None:
    """Fill the playable URL of a new or not yet resolved promoted track."""
    url = str(entry.get("url") or "").strip()
    audio_url = str(entry.get("audio_url") or "").strip()
    provider = provider_for(url)
    if provider is None:
        track.kind, track.url, track.source_url = "url", check_track_url(url), None
        return
    track.kind = provider.id
    if audio_url:
        track.url, track.source_url = check_track_url(audio_url), url
        return
    resolved = await provider.resolve(url)
    track.url, track.source_url = resolved.audio_url, resolved.source_url
    track.title = track.title or (resolved.title or "")


async def _sync_track(
    db: AsyncSession, existing: dict[str, UserMusicTrack], playlist_key: str, entry: Any
) -> Optional[UserMusicTrack]:
    """Create or update one promoted track; returns it when it can be played."""
    url = str(entry.get("url") or "").strip() if isinstance(entry, dict) else ""
    if not url:
        return None
    key = _track_key(playlist_key, url)
    track = existing.get(key)
    if track is None:
        track = UserMusicTrack(user_id=None, promoted_key=key, title="")
        db.add(track)
        existing[key] = track
    track.title = clean_text(entry.get("title"), MAX_TITLE_CHARS) or track.title
    track.artist = clean_text(entry.get("artist"), MAX_TITLE_CHARS)
    if not track.url:
        try:
            await _resolve_track(track, entry)
        except MusicInputError as error:
            logger.warning("Promoted track %s not playable yet: %s", url, error)
    track.title = track.title or "Untitled"
    await db.flush()
    return track if track.url else None


async def _sync_playlist(
    db: AsyncSession,
    playlists: dict[str, UserMusicPlaylist],
    tracks: dict[str, UserMusicTrack],
    entry: dict[str, Any],
    position: int,
) -> None:
    key = str(entry["key"])
    playlist = playlists.get(key) or UserMusicPlaylist(user_id=None, promoted_key=key)
    playlist.name = clean_text(entry.get("name"), 80) or key
    playlist.description = clean_description(entry.get("description"))
    try:
        playlist.link_url = check_link_url(entry.get("link_url"))
    except MusicInputError as error:
        logger.warning("Promoted playlist %s: link ignored (%s)", key, error)
        playlist.link_url = None
    playlist.shuffle = bool(entry.get("shuffle", True))
    playlist.position = position
    raw_tracks = entry.get("tracks")
    if not isinstance(raw_tracks, list):
        raw_tracks = []
    ids: list[str] = []
    for raw in raw_tracks:
        track = await _sync_track(db, tracks, key, raw)
        if track is not None:
            ids.append(track.id)
    playlist.track_ids = list(dict.fromkeys(ids))
    if key not in playlists:
        db.add(playlist)
        playlists[key] = playlist


async def sync_promoted_playlists(db: AsyncSession, path: Optional[str] = None) -> int:
    """Import the promoted playlists file; returns the number of promoted playlists."""
    entries = load_promoted_file(path)
    playlist_rows = await db.execute(
        select(UserMusicPlaylist).where(UserMusicPlaylist.user_id.is_(None))
    )
    playlists = {p.promoted_key or "": p for p in playlist_rows.scalars()}
    track_rows = await db.execute(select(UserMusicTrack).where(UserMusicTrack.user_id.is_(None)))
    tracks = {t.promoted_key or "": t for t in track_rows.scalars()}
    for position, entry in enumerate(entries):
        await _sync_playlist(db, playlists, tracks, entry, position)
    wanted = {str(entry["key"]) for entry in entries}
    used: set[str] = set()
    for key, playlist in playlists.items():
        if key in wanted:
            used.update(playlist.track_ids or [])
            continue
        await db.delete(playlist)
    for track in tracks.values():
        if track.id not in used:
            await db.delete(track)
    await db.commit()
    return len(entries)
