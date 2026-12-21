"""A player's Talewyrd deck in 'My decks'."""

from __future__ import annotations

from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserCardDeck(Base, TimestampMixin):
    __tablename__ = "user_card_decks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    variant: Mapped[str] = mapped_column(String(20), nullable=False, default="standard")
    image_style: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    # Cover: an own image wins over a chosen card; neither = the first illustrated card.
    cover_card_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    cover_image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cards: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # Identity across servers, given on the first export or taken from an imported package.
    origin_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    # Package release and content hash of the last import; a different hash = edited since then.
    source_release: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # The player's own last exported version and its content hash: other content needs a new one.
    released_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    released_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # Author, copyright and license of an imported deck, kept for the next export.
    credits: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
