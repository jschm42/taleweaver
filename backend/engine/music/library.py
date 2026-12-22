"""Database access for the player's own music: tracks and profiles, and the page payload.

Every function works on one user's rows only; a row of another user is reported as missing.
Promoted tracks and playlists (no ``user_id``) are visible to every player but never editable.
Playlists live in ``playlists.py``; the page and game view payloads in ``payloads.py``.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.music.catalog import (
    MAX_PROFILE_NAME_CHARS,
    MAX_PROFILES,
    MAX_TITLE_CHARS,
    MAX_TRACKS,
    MusicInputError,
    check_track_url,
    clean_text,
    normalize_situations,
)
from backend.engine.music.uploads import quota_bytes, remove_upload, signed_file_url
from backend.models.user_music import UserMusicPlaylist, UserMusicProfile, UserMusicTrack


def track_card(track: UserMusicTrack) -> dict[str, Any]:
    """A track for the client; an upload gets a fresh signed playback link."""
    url = signed_file_url(track.id) if track.kind == "upload" else track.url
    return {
        "id": track.id,
        "kind": track.kind,
        "title": track.title,
        "artist": track.artist,
        "url": url,
        "file_size": track.file_size,
        "promoted": track.user_id is None,
    }


def profile_card(profile: UserMusicProfile, known_playlist_ids: set[str]) -> dict[str, Any]:
    return {
        "id": profile.id,
        "name": profile.name,
        "situations": normalize_situations(profile.situations, known_playlist_ids),
    }


async def list_tracks(db: AsyncSession, user_id: str) -> list[UserMusicTrack]:
    """The player's own tracks, oldest first."""
    rows = await db.execute(
        select(UserMusicTrack)
        .where(UserMusicTrack.user_id == user_id)
        .order_by(UserMusicTrack.created_at)
    )
    return list(rows.scalars())


async def visible_tracks(db: AsyncSession, user_id: str) -> dict[str, UserMusicTrack]:
    """The player's own tracks and every promoted track, by id."""
    rows = await db.execute(
        select(UserMusicTrack).where(
            or_(UserMusicTrack.user_id == user_id, UserMusicTrack.user_id.is_(None))
        )
    )
    return {track.id: track for track in rows.scalars()}


async def list_profiles(db: AsyncSession, user_id: str) -> list[UserMusicProfile]:
    rows = await db.execute(
        select(UserMusicProfile)
        .where(UserMusicProfile.user_id == user_id)
        .order_by(UserMusicProfile.created_at)
    )
    return list(rows.scalars())


async def owned_track(db: AsyncSession, user_id: str, track_id: str) -> Optional[UserMusicTrack]:
    rows = await db.execute(
        select(UserMusicTrack).where(
            UserMusicTrack.id == track_id, UserMusicTrack.user_id == user_id
        )
    )
    return rows.scalars().first()


async def owned_profile(
    db: AsyncSession, user_id: str, profile_id: str
) -> Optional[UserMusicProfile]:
    rows = await db.execute(
        select(UserMusicProfile).where(
            UserMusicProfile.id == profile_id, UserMusicProfile.user_id == user_id
        )
    )
    return rows.scalars().first()


async def count_rows(db: AsyncSession, model: Any, user_id: str) -> int:
    total = await db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))
    return int(total or 0)


def apply_track_fields(track: UserMusicTrack, data: dict[str, Any]) -> None:
    """Validate and copy title, artist and link onto ``track`` (uploads keep their file)."""
    if track.kind != "upload":
        track.url = check_track_url(data.get("url"))
    track.title = clean_text(data.get("title"), MAX_TITLE_CHARS, "A track needs a title.") or ""
    track.artist = clean_text(data.get("artist"), MAX_TITLE_CHARS)


async def ensure_track_room(db: AsyncSession, user_id: str) -> None:
    if await count_rows(db, UserMusicTrack, user_id) >= MAX_TRACKS:
        raise MusicInputError(f"Your music library holds at most {MAX_TRACKS} tracks.")


async def ensure_upload_room(db: AsyncSession, user_id: str, size: int) -> None:
    """Raises when a file of ``size`` bytes does not fit into the player's upload space."""
    used = await db.scalar(
        select(func.coalesce(func.sum(UserMusicTrack.file_size), 0)).where(
            UserMusicTrack.user_id == user_id
        )
    )
    if int(used or 0) + size > quota_bytes():
        raise MusicInputError("Your upload space is full. Delete uploaded tracks first.")


async def create_track(db: AsyncSession, user_id: str, data: dict[str, Any]) -> UserMusicTrack:
    await ensure_track_room(db, user_id)
    track = UserMusicTrack(user_id=user_id, kind="url")
    apply_track_fields(track, data)
    db.add(track)
    return track


async def visible_playlist_ids(db: AsyncSession, user_id: str) -> set[str]:
    rows = await db.execute(
        select(UserMusicPlaylist.id).where(
            or_(UserMusicPlaylist.user_id == user_id, UserMusicPlaylist.user_id.is_(None))
        )
    )
    return set(rows.scalars())


async def apply_profile_fields(
    db: AsyncSession, profile: UserMusicProfile, data: dict[str, Any]
) -> None:
    profile.name = (
        clean_text(data.get("name"), MAX_PROFILE_NAME_CHARS, "A profile needs a name.") or ""
    )
    known = await visible_playlist_ids(db, profile.user_id)
    profile.situations = normalize_situations(data.get("situations"), known)


async def create_profile(db: AsyncSession, user_id: str, data: dict[str, Any]) -> UserMusicProfile:
    if await count_rows(db, UserMusicProfile, user_id) >= MAX_PROFILES:
        raise MusicInputError(f"You can keep at most {MAX_PROFILES} music profiles.")
    profile = UserMusicProfile(user_id=user_id)
    await apply_profile_fields(db, profile, data)
    db.add(profile)
    return profile


async def delete_track(db: AsyncSession, track: UserMusicTrack) -> None:
    """Delete ``track``, its uploaded file, and take it out of the owner's playlists."""
    owner = track.user_id or ""
    rows = await db.execute(select(UserMusicPlaylist).where(UserMusicPlaylist.user_id == owner))
    for playlist in rows.scalars():
        ids = playlist.track_ids if isinstance(playlist.track_ids, list) else []
        if track.id in ids:
            playlist.track_ids = [i for i in ids if i != track.id]
    if track.kind == "upload":
        remove_upload(owner, track.file_name)
    await db.delete(track)
