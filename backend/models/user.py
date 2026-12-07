from datetime import datetime
from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"
    # Lets the plain (non-column) settings attributes below carry type annotations.
    __allow_unmapped__ = True

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    email: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )
    # Nullable for users created via external OIDC/OAuth login (no local password).
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Self-registered accounts start inactive and cannot log in until an admin activates them.
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="user"
    )  # "admin" or "user"

    profile_image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    bio: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    default_language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    has_imported_defaults: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Bumped on every password change/reset; JWTs carrying an older version are rejected.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # SHA-256 hashes of unused one-time recovery codes (plaintext is shown to the user once).
    recovery_code_hashes: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    # Admin-issued one-time password reset link (SHA-256 of the token + expiry).
    password_reset_token_hash: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True
    )
    password_reset_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Server-wide settings, read at runtime from ``ServerSettings`` (not stored per user).
    # ``backend.core.global_settings.apply_global_settings`` fills them on every loaded user,
    # so LLM, image and TTS code can keep reading ``user.llm_settings`` & co.
    # ``encrypted_api_keys`` holds the *effective* keys (server or personal, per key policy).
    encrypted_api_keys: Optional[dict[str, str]] = None
    llm_settings: Optional[dict[str, Any]] = None
    t2i_settings: Optional[dict[str, Any]] = None
    tts_settings: Optional[dict[str, Any]] = None
    image_styles_catalog: Optional[list[dict[str, Any]]] = None
    tone_catalog: Optional[list[dict[str, Any]]] = None

    # The player's own provider keys ({provider: ciphertext}), used when the key policy allows
    # them (backend/core/api_keys.py). Never returned by any endpoint.
    personal_api_keys: Mapped[Optional[dict[str, str]]] = mapped_column(JSON, nullable=True)
    # Admin-set key policy for this user only; same shape as ServerSettings.api_key_policy.
    api_key_policy_overrides: Mapped[Optional[dict[str, str]]] = mapped_column(JSON, nullable=True)

    # Player-owned game preferences (Auto-Speak); shared ones live in ServerSettings.
    game_settings: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Setup wizard progress, per user (not a server setting): {"state": "pending", "visuals_opt_out": false}
    setup_wizard: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Award System: stores earned awards as a list of objects
    # [{"key": "...", "tier": "gold", "adventure_title": "...", "session_id": "...", "earned_at": "..."}]
    earned_awards: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)

    # Game Log: stores history of completed or game-over sessions
    # [{"session_id": "...", "adventure_title": "...", "status": "completed|game_over", "note": "...", "ended_at": "..."}]
    game_log: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)

    @property
    def personal_key_providers(self) -> list[str]:
        """Providers with a stored personal key (names only, for the admin user list)."""
        return sorted(p for p, key in (self.personal_api_keys or {}).items() if key)

    @property
    def recovery_codes_remaining(self) -> int:
        return len(self.recovery_code_hashes or [])
