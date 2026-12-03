"""Admin endpoints for authentication/OIDC/OAuth settings."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_admin
from backend.core.auth_settings import normalize_auth_settings, public_auth_settings
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.core.security import encryption_util
from backend.models.external_identity import ExternalIdentity
from backend.models.user import User

router = APIRouter(prefix="/settings/auth", tags=["Settings"])


class OidcPayload(BaseModel):
    enabled: bool = False
    issuer_url: str = ""
    client_id: str = ""
    client_secret: Optional[str] = None
    clear_client_secret: bool = False
    scopes: list[str] = Field(default_factory=lambda: ["openid", "profile", "email"])
    auto_discover: bool = True
    pkce_s256: bool = True
    disable_password_login: bool = False
    auto_approve_users: bool = False
    username_claim: str = "preferred_username"
    email_claim: str = "email"
    name_claim: str = "name"


class McpOAuthPayload(BaseModel):
    internal_enabled: bool = False
    allow_dynamic_client_registration: bool = False
    external_enabled: bool = False
    external_issuer_url: str = ""
    external_audience: str = ""
    external_jwks_url: str = ""
    external_client_id: str = ""
    external_auto_provision: bool = False


class AuthSettingsPayload(BaseModel):
    password_login_enabled: bool = True
    oidc: OidcPayload = Field(default_factory=OidcPayload)
    mcp_oauth: McpOAuthPayload = Field(default_factory=McpOAuthPayload)


@router.get("")
async def get_auth_settings(
    db: AsyncSession = Depends(get_db), _admin=Depends(get_current_admin)
) -> dict[str, Any]:
    server = await read_server_settings(db)
    return public_auth_settings(server.auth_settings)


def _require(condition: Any, detail: str) -> None:
    if not condition:
        raise HTTPException(status_code=400, detail=detail)


def _prepare_oidc(oidc: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Store an optional client secret and validate enabled OIDC settings."""
    secret = (oidc.pop("client_secret", None) or "").strip()
    clear_secret = bool(oidc.pop("clear_client_secret", False))
    if clear_secret:
        oidc["client_secret_encrypted"] = None
    elif secret:
        oidc["client_secret_encrypted"] = encryption_util.encrypt_key(secret)
    else:
        oidc["client_secret_encrypted"] = (current.get("oidc") or {}).get("client_secret_encrypted")
    if oidc.get("enabled"):
        _validate_oidc(oidc)
    return oidc


def _validate_oidc(oidc: dict[str, Any]) -> None:
    _require((oidc.get("issuer_url") or "").strip(), "OIDC issuer_url is required when enabled.")
    _require((oidc.get("client_id") or "").strip(), "OIDC client_id is required when enabled.")
    _require(oidc.get("pkce_s256", True), "PKCE S256 is required.")
    _require(
        oidc.get("client_secret_encrypted"),
        "OIDC confidential client_secret is required.",
    )


def _apply_password_login(oidc: dict[str, Any], data: dict[str, Any]) -> None:
    if not oidc.get("disable_password_login"):
        return
    _require(
        oidc.get("enabled"),
        "Enable and configure OIDC before disabling password login to avoid admin lockout.",
    )
    data["password_login_enabled"] = False


async def _require_sso_admin(db: AsyncSession) -> None:
    """Keep at least one break-glass path into the admin account.

    SSO-only mode is refused while no active admin has a linked external
    identity, because that admin could otherwise never sign in again.
    """
    linked_admin = (
        await db.execute(
            select(User.id)
            .join(ExternalIdentity, ExternalIdentity.user_id == User.id)
            .where(User.role == "admin", User.is_active.is_(True))
            .limit(1)
        )
    ).first()
    _require(
        linked_admin is not None,
        "At least one active admin must have signed in through SSO before password login can be disabled.",
    )


def _validate_mcp_oauth(mcp_oauth: dict[str, Any]) -> None:
    if not mcp_oauth.get("external_enabled"):
        return
    _require(
        str(mcp_oauth.get("external_issuer_url") or "").strip(),
        "External MCP OAuth issuer_url is required when enabled.",
    )
    _require(
        str(mcp_oauth.get("external_audience") or "").strip(),
        "External MCP OAuth audience is required when enabled.",
    )


@router.post("")
async def update_auth_settings(
    payload: AuthSettingsPayload,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
) -> dict[str, Any]:
    server = await get_server_settings_for_update(db)
    current = normalize_auth_settings(server.auth_settings)
    data = payload.model_dump()
    oidc = _prepare_oidc(dict(data.get("oidc") or {}), current)
    _apply_password_login(oidc, data)
    if not data.get("password_login_enabled", True):
        await _require_sso_admin(db)
    mcp_oauth = data.get("mcp_oauth") or {}
    _validate_mcp_oauth(mcp_oauth)
    data["mcp_oauth"] = mcp_oauth
    data["oidc"] = oidc
    server.auth_settings = normalize_auth_settings(data)
    await db.commit()
    return public_auth_settings(server.auth_settings)
