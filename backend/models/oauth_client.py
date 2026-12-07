"""OAuth clients registered for TaleWeaver's internal OAuth/OIDC flows."""

from __future__ import annotations

from typing import Optional

import uuid6
from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class OAuthClient(Base, TimestampMixin):
    """A confidential or public OAuth client."""

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    client_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    # SHA-256 hash for confidential clients; null for public clients.
    client_secret_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    redirect_uris: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    grant_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    response_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    scope: Mapped[str] = mapped_column(String(500), nullable=False, default="openid profile email")
    token_endpoint_auth_method: Mapped[str] = mapped_column(
        String(50), nullable=False, default="client_secret_basic"
    )
    is_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_dynamic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
