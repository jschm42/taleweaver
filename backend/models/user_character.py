"""A player's library character: a hero sheet they bring into adventures that allow it.

Spec: docs/specs/selectable_protagonists.md (section 6). The sheet has the shape of an
adventure's hero preset (``engine/characters/sheet.py``); its id is the row id.
"""

from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class UserCharacter(Base, TimestampMixin):
    __tablename__ = "user_characters"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sheet: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # Last image style used for the portrait: a catalog id or a free description.
    image_style: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    # Optional saved favourite Talewyrd deck id for portal duels.
    favorite_deck_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
