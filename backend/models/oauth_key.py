"""Persistent signing keys for the built-in OAuth authorization server."""

from __future__ import annotations

import uuid6
from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class OAuthSigningKey(Base, TimestampMixin):
    """An RSA signing key used for internal OAuth access and ID tokens."""

    __tablename__ = "oauth_signing_keys"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    kid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    private_jwk_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    public_jwk: Mapped[dict] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
