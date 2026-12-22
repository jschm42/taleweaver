"""A player's own Talewyrd card definition stored in 'My cards'."""

from __future__ import annotations

from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserCard(Base, TimestampMixin):
    __tablename__ = "user_cards"
    __table_args__ = (UniqueConstraint("user_id", "card_id", name="uq_user_cards_user_card"),)

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    card_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    set_label: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="own")
    image_style: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # Identity across servers, given on the first export or taken from an imported package.
    origin_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    # Package release and content hash of the last import; a different hash = edited since then.
    source_release: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # The player's own last exported version and its content hash: other content needs a new one.
    released_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    released_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
