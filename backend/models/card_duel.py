"""Standalone portal Talewyrd duels outside adventures."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class CardDuel(Base, TimestampMixin):
    __tablename__ = "card_duels"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    variant: Mapped[str] = mapped_column(String(20), nullable=False, default="quick")
    player_character_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("user_characters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    player_name: Mapped[str] = mapped_column(String(120), nullable=False, default="You")
    player_portrait: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    player_deck_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    player_deck_name: Mapped[str] = mapped_column(String(120), nullable=False)
    opponent_character_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("user_characters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    opponent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    opponent_portrait: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    opponent_deck_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    opponent_deck_name: Mapped[str] = mapped_column(String(120), nullable=False)
    opponent_skill: Mapped[str] = mapped_column(String(20), nullable=False, default="adept")
    opponent_style: Mapped[str] = mapped_column(String(20), nullable=False, default="aggressive")
    # None = a plain design, which the client keeps as a browser preference.
    arena_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("user_card_arenas.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    state_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    turns_played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
