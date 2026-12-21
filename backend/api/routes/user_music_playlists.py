"""Playlists of the player's own music (docs/specs/player_music.md).

Players create, edit and delete their own playlists; promoted playlists (shipped with
TaleWeaver) are listed for everyone but answer 404 to every change, like another player's.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.user_music import bad_input, store_preferences
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.music.catalog import MusicInputError
from backend.engine.music.library import visible_tracks
from backend.engine.music.playlists import (
    apply_playlist_fields,
    create_playlist,
    delete_playlist,
    owned_playlist,
    playlist_card,
)
from backend.engine.music.preferences import read_music_preferences
from backend.models.user import User
from backend.models.user_music import UserMusicPlaylist

router = APIRouter(prefix="/music/playlists", tags=["Music"])


class PlaylistWrite(BaseModel):
    name: str = Field(default="", max_length=500)
    description: Optional[str] = Field(default=None, max_length=5000)
    link_url: Optional[str] = Field(default=None, max_length=4000)
    shuffle: bool = True
    track_ids: list[str] = Field(default_factory=list, max_length=1000)


async def _playlist_or_404(db: AsyncSession, user: User, playlist_id: str) -> UserMusicPlaylist:
    playlist = await owned_playlist(db, user.id, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="Playlist not found.")
    return playlist


async def _response(db: AsyncSession, user: User, playlist: UserMusicPlaylist) -> dict[str, Any]:
    return playlist_card(playlist, await visible_tracks(db, user.id))


@router.post("")
async def add_playlist(
    body: PlaylistWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        playlist = await create_playlist(db, current_user.id, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return await _response(db, current_user, playlist)


@router.put("/{playlist_id}")
async def update_playlist(
    playlist_id: str,
    body: PlaylistWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    playlist = await _playlist_or_404(db, current_user, playlist_id)
    try:
        await apply_playlist_fields(db, playlist, body.model_dump())
    except MusicInputError as error:
        raise bad_input(error) from error
    await db.commit()
    return await _response(db, current_user, playlist)


@router.delete("/{playlist_id}", status_code=204)
async def remove_playlist(
    playlist_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    playlist = await _playlist_or_404(db, current_user, playlist_id)
    await delete_playlist(db, playlist)
    prefs = read_music_preferences(current_user.game_settings)
    if prefs["playlist_id"] == playlist_id:
        store_preferences(current_user, prefs["mode"], None, None)
    await db.commit()
