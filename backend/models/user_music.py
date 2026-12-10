"""A player's own music: tracks (direct audio URLs) and profiles that map game situations to tracks.

Spec: docs/specs/player_music.md. The music never belongs to an adventure: the client plays the
active profile's playlist for the current situation where the adventure has no track of its own
(or always, in the player's "own music" mode).
"""

from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserMusicTrack(Base, TimestampMixin):
    __tablename__ = "user_music_tracks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # "url": a direct audio file or stream the browser plays itself (the server never fetches it).
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="url")
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    artist: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)


class UserMusicProfile(Base, TimestampMixin):
    __tablename__ = "user_music_profiles"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    # {situation: [track id, ...]}, situations from backend.engine.music.catalog.SITUATIONS.
    situations: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    shuffle: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
