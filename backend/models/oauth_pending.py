"""Pending OAuth authorization requests requiring explicit user consent."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import uuid6
from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class OAuthPendingAuthorization(Base, TimestampMixin):
    __tablename__ = "oauth_pending_authorizations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    # Bound to a user only after an authenticated SPA consent screen fetches it.
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    client_id: Mapped[str] = mapped_column(String(128), nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    state: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    code_challenge: Mapped[str] = mapped_column(String(255), nullable=False)
    code_challenge_method: Mapped[str] = mapped_column(String(10), nullable=False, default="S256")
    resource: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nonce: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
