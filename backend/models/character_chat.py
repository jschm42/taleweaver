"""Database models for Character Chat (Phase C, docs/specs/character_chat.md)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


def _utcnow() -> datetime:
    return datetime.now(UTC)


class CharacterChat(Base, TimestampMixin):
    """A saved conversation between the player and 1 to 5 library characters."""

    __tablename__ = "character_chats"
    __table_args__ = (
        Index("ix_character_chats_user_id_last_activity", "user_id", "last_activity_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    situation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ui_skin: Mapped[str] = mapped_column(String(32), nullable=False, default="classic")
    members: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    player_character_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    summary_until_message_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class CharacterChatMessage(Base, TimestampMixin):
    """A single message in a character chat (one row per player message or character reply)."""

    __tablename__ = "character_chat_messages"
    __table_args__ = (
        Index("ix_character_chat_messages_chat_id_created_at", "chat_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    chat_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("character_chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender: Mapped[str] = mapped_column(String(20), nullable=False)
    speaker_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    speaker_name: Mapped[str] = mapped_column(String(120), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
