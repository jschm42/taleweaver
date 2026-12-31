"""One applied change of the editor assistant with everything needed to take it back."""

from datetime import datetime
from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class EditorChange(Base, TimestampMixin):
    __tablename__ = "editor_changes"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    template_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("adventure_templates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    # Entries of ``engine/adventures/json_changes.py``.
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    undone_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
