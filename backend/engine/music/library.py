"""Database access for the player's own music: tracks, profiles and the active playlist.

Every function works on one user's rows only; a row of another user is reported as missing.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, select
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
from backend.engine.music.preferences import read_music_preferences
from backend.models.user_music import UserMusicProfile, UserMusicTrack


def track_card(track: UserMusicTrack) -> dict[str, Any]:
    return {
        "id": track.id,
        "kind": track.kind,
        "title": track.title,
        "artist": track.artist,
        "url": track.url,
    }


def profile_card(profile: UserMusicProfile, known_ids: set[str]) -> dict[str, Any]:
    return {
        "id": profile.id,
        "name": profile.name,
        "shuffle": bool(profile.shuffle),
        "situations": normalize_situations(profile.situations, known_ids),
    }


async def list_tracks(db: AsyncSession, user_id: str) -> list[UserMusicTrack]:
    rows = await db.execute(
        select(UserMusicTrack)
        .where(UserMusicTrack.user_id == user_id)
        .order_by(UserMusicTrack.created_at)
    )
    return list(rows.scalars())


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


async def _count(db: AsyncSession, model: Any, user_id: str) -> int:
    total = await db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))
    return int(total or 0)


def apply_track_fields(track: UserMusicTrack, data: dict[str, Any]) -> None:
    """Validate and copy title, artist and URL onto ``track``."""
    track.title = clean_text(data.get("title"), MAX_TITLE_CHARS, "A track needs a title.") or ""
    track.artist = clean_text(data.get("artist"), MAX_TITLE_CHARS)
    track.url = check_track_url(data.get("url"))
    track.kind = "url"


async def create_track(db: AsyncSession, user_id: str, data: dict[str, Any]) -> UserMusicTrack:
    if await _count(db, UserMusicTrack, user_id) >= MAX_TRACKS:
        raise MusicInputError(f"Your music library holds at most {MAX_TRACKS} tracks.")
    track = UserMusicTrack(user_id=user_id)
    apply_track_fields(track, data)
    db.add(track)
    return track


async def apply_profile_fields(
    db: AsyncSession, profile: UserMusicProfile, data: dict[str, Any]
) -> None:
    profile.name = (
        clean_text(data.get("name"), MAX_PROFILE_NAME_CHARS, "A profile needs a name.") or ""
    )
    known = {track.id for track in await list_tracks(db, profile.user_id)}
    profile.situations = normalize_situations(data.get("situations"), known)
    profile.shuffle = bool(data.get("shuffle", True))


async def create_profile(db: AsyncSession, user_id: str, data: dict[str, Any]) -> UserMusicProfile:
    if await _count(db, UserMusicProfile, user_id) >= MAX_PROFILES:
        raise MusicInputError(f"You can keep at most {MAX_PROFILES} music profiles.")
    profile = UserMusicProfile(user_id=user_id)
    await apply_profile_fields(db, profile, data)
    db.add(profile)
    return profile


async def library_payload(
    db: AsyncSession, user_id: str, game_settings: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """Everything the "My music" page shows: tracks, profiles and the preferences."""
    tracks = await list_tracks(db, user_id)
    known = {track.id for track in tracks}
    return {
        "tracks": [track_card(track) for track in tracks],
        "profiles": [profile_card(p, known) for p in await list_profiles(db, user_id)],
        "preferences": read_music_preferences(game_settings),
    }


async def active_playlists(
    db: AsyncSession, user_id: str, game_settings: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """What the game view plays: the mode and the active profile with resolved tracks.

    ``profile`` is None when the player chose none, the profile is gone or the mode is
    "adventure"; the client then plays only the adventure's music.
    """
    prefs = read_music_preferences(game_settings)
    profile_id = prefs["profile_id"]
    profile = await owned_profile(db, user_id, profile_id) if profile_id else None
    if profile is None or prefs["mode"] == "adventure":
        return {"mode": prefs["mode"], "profile": None}
    tracks = {track.id: track for track in await list_tracks(db, user_id)}
    situations = normalize_situations(profile.situations, set(tracks))
    return {
        "mode": prefs["mode"],
        "profile": {
            "id": profile.id,
            "name": profile.name,
            "shuffle": bool(profile.shuffle),
            "situations": {
                key: [track_card(tracks[i]) for i in ids] for key, ids in situations.items()
            },
        },
    }


async def delete_track(db: AsyncSession, track: UserMusicTrack) -> None:
    """Delete ``track`` and take it out of the owner's profiles."""
    for profile in await list_profiles(db, track.user_id):
        situations = profile.situations if isinstance(profile.situations, dict) else {}
        profile.situations = {
            key: [i for i in ids if i != track.id]
            for key, ids in situations.items()
            if isinstance(ids, list)
        }
    await db.delete(track)
