"""Playlists of the player's own music: name, description, a link and ordered tracks.

A playlist holds the player's own tracks and may also hold promoted tracks. Promoted
playlists (``user_id`` None, ``promoted.py``) are listed for every player before their own and
can be played, chosen in profiles and as the active music, but never changed or deleted.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.music.catalog import (
    MAX_DESCRIPTION_CHARS,
    MAX_PLAYLIST_NAME_CHARS,
    MAX_PLAYLISTS,
    MusicInputError,
    check_link_url,
    clean_text,
    normalize_track_ids,
)
from backend.engine.music.library import count_rows, track_card, visible_tracks
from backend.models.user_music import UserMusicPlaylist, UserMusicProfile, UserMusicTrack


def clean_description(raw: Any) -> Optional[str]:
    """Trimmed text that keeps its line breaks, clipped to ``MAX_DESCRIPTION_CHARS``."""
    lines = [" ".join(line.split()) for line in str(raw or "").strip().splitlines()]
    text = "\n".join(lines).strip()[:MAX_DESCRIPTION_CHARS]
    return text or None


def playlist_card(
    playlist: UserMusicPlaylist, tracks: dict[str, UserMusicTrack], with_tracks: bool = False
) -> dict[str, Any]:
    """A playlist for the client; ``track_ids`` drops tracks that no longer exist."""
    ids = normalize_track_ids(playlist.track_ids, set(tracks))
    card: dict[str, Any] = {
        "id": playlist.id,
        "name": playlist.name,
        "description": playlist.description,
        "link_url": playlist.link_url,
        "shuffle": bool(playlist.shuffle),
        "track_ids": ids,
        "promoted": playlist.user_id is None,
    }
    if with_tracks or playlist.user_id is None:
        card["tracks"] = [track_card(tracks[i]) for i in ids]
    return card


async def list_visible_playlists(db: AsyncSession, user_id: str) -> list[UserMusicPlaylist]:
    """Promoted playlists first (in their file order), then the player's own, oldest first."""
    rows = await db.execute(
        select(UserMusicPlaylist).where(
            or_(UserMusicPlaylist.user_id.is_(None), UserMusicPlaylist.user_id == user_id)
        )
    )
    playlists = list(rows.scalars())
    promoted = sorted((p for p in playlists if p.user_id is None), key=lambda p: p.position)
    own = sorted((p for p in playlists if p.user_id is not None), key=lambda p: p.created_at)
    return promoted + own


async def visible_playlist(
    db: AsyncSession, user_id: str, playlist_id: str
) -> Optional[UserMusicPlaylist]:
    """One of the player's playlists or a promoted one."""
    rows = await db.execute(
        select(UserMusicPlaylist).where(
            UserMusicPlaylist.id == playlist_id,
            or_(UserMusicPlaylist.user_id == user_id, UserMusicPlaylist.user_id.is_(None)),
        )
    )
    return rows.scalars().first()


async def owned_playlist(
    db: AsyncSession, user_id: str, playlist_id: str
) -> Optional[UserMusicPlaylist]:
    """One of the player's own playlists (never a promoted one)."""
    rows = await db.execute(
        select(UserMusicPlaylist).where(
            UserMusicPlaylist.id == playlist_id, UserMusicPlaylist.user_id == user_id
        )
    )
    return rows.scalars().first()


async def apply_playlist_fields(
    db: AsyncSession, playlist: UserMusicPlaylist, data: dict[str, Any]
) -> None:
    playlist.name = (
        clean_text(data.get("name"), MAX_PLAYLIST_NAME_CHARS, "A playlist needs a name.") or ""
    )
    playlist.description = clean_description(data.get("description"))
    playlist.link_url = check_link_url(data.get("link_url"))
    playlist.shuffle = bool(data.get("shuffle", True))
    known = set(await visible_tracks(db, playlist.user_id or ""))
    playlist.track_ids = normalize_track_ids(data.get("track_ids"), known)


async def create_playlist(
    db: AsyncSession, user_id: str, data: dict[str, Any]
) -> UserMusicPlaylist:
    if await count_rows(db, UserMusicPlaylist, user_id) >= MAX_PLAYLISTS:
        raise MusicInputError(f"You can keep at most {MAX_PLAYLISTS} playlists.")
    playlist = UserMusicPlaylist(user_id=user_id)
    await apply_playlist_fields(db, playlist, data)
    db.add(playlist)
    return playlist


async def delete_playlist(db: AsyncSession, playlist: UserMusicPlaylist) -> None:
    """Delete ``playlist`` and take it out of the owner's profiles (its tracks stay)."""
    rows = await db.execute(
        select(UserMusicProfile).where(UserMusicProfile.user_id == playlist.user_id)
    )
    for profile in rows.scalars():
        situations = profile.situations if isinstance(profile.situations, dict) else {}
        if playlist.id in situations.values():
            profile.situations = {k: v for k, v in situations.items() if v != playlist.id}
    await db.delete(playlist)
