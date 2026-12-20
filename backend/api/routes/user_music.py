"""The player's own music (docs/specs/player_music.md): tracks, profiles and preferences.

Every endpoint works on the current user's rows only; another user's id answers 404. The
server stores stream URLs but never requests them: the browser plays them directly. Song page
links of known providers (Suno) are looked up once on their fixed host when a track is saved.
Playlists: ``user_music_playlists.py``; uploaded files: ``user_music_files.py``.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.global_settings import personal_game_settings
from backend.engine.music.catalog import MusicInputError
from backend.engine.music.library import (
    apply_profile_fields,
    apply_track_fields,
    create_profile,
    create_track,
    delete_track,
    owned_profile,
    owned_track,
    profile_card,
    track_card,
    visible_playlist_ids,
)
from backend.engine.music.payloads import active_music, choice_options, library_payload
from backend.engine.music.playlists import visible_playlist
from backend.engine.music.preferences import read_music_preferences, with_music_preferences
from backend.models.user import User
from backend.models.user_music import UserMusicProfile, UserMusicTrack

router = APIRouter(prefix="/music", tags=["Music"])


class TrackWrite(BaseModel):
    title: str = Field(default="", max_length=500)
    artist: Optional[str] = Field(default=None, max_length=500)
    url: str = Field(default="", max_length=4000)


class ProfileWrite(BaseModel):
    name: str = Field(default="", max_length=500)
    situations: dict[str, Optional[str]] = Field(default_factory=dict)


class PreferencesWrite(BaseModel):
    mode: Literal["adventure", "fill", "own"] = "fill"
    profile_id: Optional[str] = Field(default=None, max_length=36)
    playlist_id: Optional[str] = Field(default=None, max_length=36)


def bad_input(error: MusicInputError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


async def _track_or_404(db: AsyncSession, user: User, track_id: str) -> UserMusicTrack:
    track = await owned_track(db, user.id, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found.")
    return track


async def _profile_or_404(db: AsyncSession, user: User, profile_id: str) -> UserMusicProfile:
    profile = await owned_profile(db, user.id, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Music profile not found.")
    return profile


async def _profile_response(db: AsyncSession, profile: UserMusicProfile) -> dict[str, Any]:
    return profile_card(profile, await visible_playlist_ids(db, profile.user_id))


@router.get("")
async def get_music_library(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await library_payload(db, current_user.id, current_user.game_settings)


@router.get("/active")
async def get_active_music(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await active_music(db, current_user.id, current_user.game_settings)


@router.get("/choices")
async def get_music_choices(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Preferences plus the profiles and playlists to choose from (profile page, in-game)."""
    return {
        "preferences": read_music_preferences(current_user.game_settings),
        **await choice_options(db, current_user.id),
    }


@router.post("/tracks")
async def add_track(
    body: TrackWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        track = await create_track(db, current_user.id, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return track_card(track)


@router.put("/tracks/{track_id}")
async def update_track(
    track_id: str,
    body: TrackWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    track = await _track_or_404(db, current_user, track_id)
    try:
        await apply_track_fields(track, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return track_card(track)


@router.delete("/tracks/{track_id}", status_code=204)
async def remove_track(
    track_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    track = await _track_or_404(db, current_user, track_id)
    await delete_track(db, track)
    await db.commit()


@router.post("/profiles")
async def add_profile(
    body: ProfileWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        profile = await create_profile(db, current_user.id, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return await _profile_response(db, profile)


@router.put("/profiles/{profile_id}")
async def update_profile(
    profile_id: str,
    body: ProfileWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    profile = await _profile_or_404(db, current_user, profile_id)
    try:
        await apply_profile_fields(db, profile, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return await _profile_response(db, profile)


@router.delete("/profiles/{profile_id}", status_code=204)
async def remove_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    profile = await _profile_or_404(db, current_user, profile_id)
    await db.delete(profile)
    prefs = read_music_preferences(current_user.game_settings)
    if prefs["profile_id"] == profile_id:
        store_preferences(current_user, prefs["mode"], None, None)
    await db.commit()


@router.put("/preferences")
async def update_preferences(
    body: PreferencesWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if body.profile_id:
        await _profile_or_404(db, current_user, body.profile_id)
    elif body.playlist_id and not await visible_playlist(db, current_user.id, body.playlist_id):
        raise HTTPException(status_code=404, detail="Playlist not found.")
    store_preferences(current_user, body.mode, body.profile_id, body.playlist_id)
    await db.commit()
    return read_music_preferences(current_user.game_settings)


def store_preferences(
    user: User, mode: str, profile_id: Optional[str], playlist_id: Optional[str]
) -> None:
    personal = personal_game_settings(user.game_settings)
    user.game_settings = with_music_preferences(personal, mode, profile_id, playlist_id)
    flag_modified(user, "game_settings")
