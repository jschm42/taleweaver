"""What the "My music" page and the game view receive from ``/api/music``.

The game view's payload (``active_music``) names the active choice (a profile or a single
playlist) and resolves, per situation, the playlist the client plays.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.music.catalog import SITUATIONS, normalize_situations
from backend.engine.music.library import (
    list_profiles,
    owned_profile,
    profile_card,
    track_card,
    visible_tracks,
)
from backend.engine.music.link_providers import provider_catalog
from backend.engine.music.playlists import (
    list_visible_playlists,
    playlist_card,
    visible_playlist,
)
from backend.engine.music.preferences import read_music_preferences
from backend.engine.music.uploads import upload_limits
from backend.models.user_music import UserMusicPlaylist, UserMusicTrack


async def library_payload(
    db: AsyncSession, user_id: str, game_settings: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """Everything the "My music" page shows."""
    tracks = await visible_tracks(db, user_id)
    playlists = await list_visible_playlists(db, user_id)
    known_playlists = {playlist.id for playlist in playlists}
    own_tracks = sorted(
        (t for t in tracks.values() if t.user_id == user_id), key=lambda t: t.created_at
    )
    return {
        "tracks": [track_card(track) for track in own_tracks],
        "playlists": [playlist_card(p, tracks) for p in playlists],
        "profiles": [profile_card(p, known_playlists) for p in await list_profiles(db, user_id)],
        "preferences": read_music_preferences(game_settings),
        "uploads": upload_limits(),
        "providers": provider_catalog(),
    }


async def choice_options(db: AsyncSession, user_id: str) -> dict[str, Any]:
    """The short lists the profile page and the in-game settings choose from."""
    playlists = await list_visible_playlists(db, user_id)
    return {
        "profiles": [{"id": p.id, "name": p.name} for p in await list_profiles(db, user_id)],
        "playlists": [
            {"id": p.id, "name": p.name, "promoted": p.user_id is None} for p in playlists
        ],
    }


def _situation(playlist: UserMusicPlaylist, tracks: dict[str, UserMusicTrack]) -> dict[str, Any]:
    card = playlist_card(playlist, tracks)
    return {
        "playlist_id": playlist.id,
        "name": playlist.name,
        "shuffle": card["shuffle"],
        "tracks": [track_card(tracks[i]) for i in card["track_ids"]],
    }


async def _profile_situations(
    db: AsyncSession, user_id: str, profile_id: str
) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    profile = await owned_profile(db, user_id, profile_id)
    if profile is None:
        return None
    tracks = await visible_tracks(db, user_id)
    playlists = {p.id: p for p in await list_visible_playlists(db, user_id)}
    chosen = normalize_situations(profile.situations, set(playlists))
    situations = {key: _situation(playlists[pid], tracks) for key, pid in chosen.items()}
    return {"kind": "profile", "id": profile.id, "name": profile.name}, situations


async def _playlist_situations(
    db: AsyncSession, user_id: str, playlist_id: str
) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    playlist = await visible_playlist(db, user_id, playlist_id)
    if playlist is None:
        return None
    tracks = await visible_tracks(db, user_id)
    # One playlist for everything: it is the exploring playlist; fights keep it, lowered.
    situations = {SITUATIONS[0]: _situation(playlist, tracks)}
    return {"kind": "playlist", "id": playlist.id, "name": playlist.name}, situations


async def active_music(
    db: AsyncSession, user_id: str, game_settings: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """What the game view plays: ``{mode, source, situations}``.

    ``source`` is None (and ``situations`` empty) when the player chose nothing, the choice is
    gone or the mode is "adventure"; the client then plays only the adventure's music.
    """
    prefs = read_music_preferences(game_settings)
    resolved = None
    if prefs["mode"] != "adventure" and prefs["profile_id"]:
        resolved = await _profile_situations(db, user_id, prefs["profile_id"])
    elif prefs["mode"] != "adventure" and prefs["playlist_id"]:
        resolved = await _playlist_situations(db, user_id, prefs["playlist_id"])
    if resolved is None:
        return {"mode": prefs["mode"], "source": None, "situations": {}}
    source, situations = resolved
    return {"mode": prefs["mode"], "source": source, "situations": situations}
