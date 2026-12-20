"""A player's own music: tracks, playlists and profiles that map game situations to playlists.

Spec: docs/specs/player_music.md. The music never belongs to an adventure: the client plays the
active playlist (or the active profile's playlist for the current situation) where the
adventure has no track of its own, or always in the player's "own music" mode.

Promoted playlists and their tracks come from ``backend/engine/music/promoted_playlists.json``:
their rows have no ``user_id`` and carry a ``promoted_key``; players can play them but never
change or delete them.
"""

from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserMusicTrack(Base, TimestampMixin):
    __tablename__ = "user_music_tracks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    # None for promoted tracks.
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # "url": a direct audio file or stream the browser plays itself (the server never fetches
    # it); "upload": a file the player uploaded (``file_name``); a link provider id such as
    # "suno": a song page (``source_url``) whose audio file (``url``) the server looked up once.
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="url")
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    artist: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    file_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    promoted_key: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)


class UserMusicPlaylist(Base, TimestampMixin):
    __tablename__ = "user_music_playlists"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    # None for promoted playlists.
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # A page about the playlist, e.g. the artist's Suno profile.
    link_url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    # Ordered track ids.
    track_ids: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    shuffle: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    promoted_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, unique=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class UserMusicProfile(Base, TimestampMixin):
    __tablename__ = "user_music_profiles"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    # {situation: playlist id}, situations from backend.engine.music.catalog.SITUATIONS.
    situations: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
