"""A player's Talewyrd arena: board design, background image and music of a duel."""

from __future__ import annotations

from typing import Optional

import uuid6
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserCardArena(Base, TimestampMixin):
    __tablename__ = "user_card_arenas"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # A skin id from backend.core.ui_theme.UI_SKINS.
    style: Mapped[str] = mapped_column(String(32), nullable=False, default="classic")
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    image_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # "track" or "playlist" of "My music"; None = silence. ``music_id`` has no foreign key: it
    # names a row of either table, and one that is gone counts as silence.
    music_kind: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    music_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
