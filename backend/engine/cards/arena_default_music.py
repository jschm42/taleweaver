"""The optional music of a default arena, added to the player's "My music" on import.

One track, or with a ``name`` a playlist::

    "music": {"tracks": [{"title": "Dirge", "artist": "Jane", "url": "https://.../dirge.mp3"}]}
    "music": {"name": "Graves", "shuffle": true, "tracks": [{"title": "Fog", "file": "fog.mp3"}]}

``url`` is a link the browser plays; ``file`` an audio file next to the arena's JSON, copied like
an upload. Tracks and playlists the player already has are used again.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Literal, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.music.catalog import (
    MAX_PLAYLIST_NAME_CHARS,
    MAX_TITLE_CHARS,
    MAX_TRACKS_PER_PLAYLIST,
    check_track_url,
)
from backend.engine.music.library import (
    create_track,
    ensure_track_room,
    ensure_upload_room,
    list_tracks,
)
from backend.engine.music.playlists import create_playlist
from backend.engine.music.uploads import check_audio_upload, remove_upload, store_upload
from backend.models.user_card_arena import UserCardArena
from backend.models.user_music import UserMusicPlaylist, UserMusicTrack

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_CHARS)
]


class DefaultTrack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    artist: Optional[Title] = None
    url: Optional[Annotated[str, AfterValidator(check_track_url)]] = None
    # A file name in the arena's folder, never a path.
    file: Optional[
        Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]*\.[a-z0-9]{2,4}$")]
    ] = None

    @model_validator(mode="after")
    def _one_source(self) -> DefaultTrack:
        if (self.url is None) == (self.file is None):
            raise ValueError("a track needs either url or file")
        return self


class DefaultMusic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, max_length=MAX_PLAYLIST_NAME_CHARS
            ),
        ]
    ] = None
    shuffle: bool = True
    tracks: list[DefaultTrack] = Field(min_length=1, max_length=MAX_TRACKS_PER_PLAYLIST)

    @model_validator(mode="after")
    def _playlist_has_a_name(self) -> DefaultMusic:
        if self.name is None and len(self.tracks) > 1:
            raise ValueError("several tracks need the name of their playlist")
        return self

    @property
    def label(self) -> str:
        return self.name or self.tracks[0].title

    @property
    def kind(self) -> Literal["track", "playlist"]:
        return "playlist" if self.name else "track"

    def files(self) -> list[str]:
        return [track.file for track in self.tracks if track.file]


class MusicImport:
    """Adds the music of one arena; ``undo_files`` removes copied files after a failure."""

    def __init__(self, db: AsyncSession, user_id: str, folder: Path) -> None:
        self._db = db
        self._user_id = user_id
        self._folder = folder
        self._stored: list[str] = []

    async def apply(self, arena: UserCardArena, music: DefaultMusic) -> None:
        """Raises ``MusicInputError`` when the player's library has no room."""
        own = await list_tracks(self._db, self._user_id)
        ids: list[str] = []
        for wanted in music.tracks:
            track = await self._track(wanted, own)
            await self._db.flush()
            own.append(track)
            ids.append(track.id)
        arena.music_kind = music.kind
        arena.music_id = await self._playlist(music, ids) if music.name else ids[0]

    def undo_files(self) -> None:
        for name in self._stored:
            remove_upload(self._user_id, name)

    async def _track(self, wanted: DefaultTrack, own: list[UserMusicTrack]) -> UserMusicTrack:
        if wanted.file:
            return await self._file_track(wanted, wanted.file, own)
        known = next((track for track in own if track.url == wanted.url), None)
        return known or await create_track(self._db, self._user_id, wanted.model_dump())

    async def _file_track(
        self, wanted: DefaultTrack, name: str, own: list[UserMusicTrack]
    ) -> UserMusicTrack:
        data = await asyncio.to_thread((self._folder / name).read_bytes)
        known = next((t for t in own if t.file_size == len(data) and t.title == wanted.title), None)
        if known:
            return known
        extension = check_audio_upload(name, data)
        await ensure_track_room(self._db, self._user_id)
        await ensure_upload_room(self._db, self._user_id, len(data))
        stored = await asyncio.to_thread(store_upload, self._user_id, extension, data)
        self._stored.append(stored)
        track = UserMusicTrack(
            user_id=self._user_id,
            kind="upload",
            title=wanted.title,
            artist=wanted.artist,
            file_name=stored,
            file_size=len(data),
        )
        self._db.add(track)
        return track

    async def _playlist(self, music: DefaultMusic, ids: list[str]) -> str:
        ids = list(dict.fromkeys(ids))
        rows = await self._db.scalars(
            select(UserMusicPlaylist).where(
                UserMusicPlaylist.user_id == self._user_id, UserMusicPlaylist.name == music.name
            )
        )
        known = next((row for row in rows if row.track_ids == ids), None)
        if known:
            return known.id
        fields = {"name": music.name, "shuffle": music.shuffle, "track_ids": ids}
        playlist = await create_playlist(self._db, self._user_id, fields)
        await self._db.flush()
        return playlist.id
