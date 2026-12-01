"""Admin endpoints for authentication/OIDC/OAuth settings."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_admin
from backend.core.auth_settings import normalize_auth_settings, public_auth_settings
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.core.security import encryption_util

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


@router.post("")
async def update_auth_settings(  # noqa: C901
    payload: AuthSettingsPayload,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
) -> dict[str, Any]:
    server = await get_server_settings_for_update(db)
    current = normalize_auth_settings(server.auth_settings)
    data = payload.model_dump()
    oidc = data.get("oidc") or {}

    secret = (oidc.pop("client_secret", None) or "").strip()
    clear_secret = bool(oidc.pop("clear_client_secret", False))
    if clear_secret:
        oidc["client_secret_encrypted"] = None
    elif secret:
        oidc["client_secret_encrypted"] = encryption_util.encrypt_key(secret)
    else:
        oidc["client_secret_encrypted"] = (current.get("oidc") or {}).get("client_secret_encrypted")

    if oidc.get("enabled"):
        if not (oidc.get("issuer_url") or "").strip():
            raise HTTPException(status_code=400, detail="OIDC issuer_url is required when enabled.")
        if not (oidc.get("client_id") or "").strip():
            raise HTTPException(status_code=400, detail="OIDC client_id is required when enabled.")
        if not oidc.get("pkce_s256", True):
            raise HTTPException(status_code=400, detail="PKCE S256 is required.")
        if not oidc.get("client_secret_encrypted"):
            raise HTTPException(
                status_code=400, detail="OIDC confidential client_secret is required."
            )

    if oidc.get("disable_password_login"):
        if not oidc.get("enabled"):
            raise HTTPException(
                status_code=400,
                detail="Enable and configure OIDC before disabling password login to avoid admin lockout.",
            )
        data["password_login_enabled"] = False

    mcp_oauth = data.get("mcp_oauth") or {}
    if mcp_oauth.get("external_enabled"):
        if not str(mcp_oauth.get("external_issuer_url") or "").strip():
            raise HTTPException(
                status_code=400, detail="External MCP OAuth issuer_url is required when enabled."
            )
        if not str(mcp_oauth.get("external_audience") or "").strip():
            raise HTTPException(
                status_code=400, detail="External MCP OAuth audience is required when enabled."
            )
    data["mcp_oauth"] = mcp_oauth

    data["oidc"] = oidc
    server.auth_settings = normalize_auth_settings(data)
    await db.commit()
    return public_auth_settings(server.auth_settings)
