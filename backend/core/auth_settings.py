"""Server-wide authentication and OAuth/OIDC configuration."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError


class OidcSettings(BaseModel):
    enabled: bool = False
    issuer_url: str = ""
    client_id: str = ""
    client_secret_encrypted: Optional[str] = None
    scopes: list[str] = Field(default_factory=lambda: ["openid", "profile", "email"])
    auto_discover: bool = True
    pkce_s256: bool = True
    disable_password_login: bool = False
    # Newly provisioned SSO users stay inactive until an admin approves them,
    # unless the administrator explicitly opts into auto-approval.
    auto_approve_users: bool = False
    username_claim: str = "preferred_username"
    email_claim: str = "email"
    name_claim: str = "name"


class McpOAuthSettings(BaseModel):
    internal_enabled: bool = False
    allow_dynamic_client_registration: bool = False
    external_enabled: bool = False
    external_issuer_url: str = ""
    external_audience: str = ""
    external_jwks_url: str = ""
    external_client_id: str = ""
    external_auto_provision: bool = False


class AuthSettings(BaseModel):
    password_login_enabled: bool = True
    oidc: OidcSettings = Field(default_factory=OidcSettings)
    mcp_oauth: McpOAuthSettings = Field(default_factory=McpOAuthSettings)


def normalize_auth_settings(raw: Optional[dict[str, Any]]) -> dict[str, Any]:
    try:
        data = AuthSettings.model_validate(dict(raw or {})).model_dump()
    except ValidationError:
        data = AuthSettings().model_dump()
    # disable_password_login implies password_login_enabled false.
    if (data.get("oidc") or {}).get("disable_password_login"):
        data["password_login_enabled"] = False
    return data


def public_auth_settings(raw: Optional[dict[str, Any]]) -> dict[str, Any]:
    data = normalize_auth_settings(raw)
    oidc = data.get("oidc") or {}
    oidc["client_secret_configured"] = bool(oidc.get("client_secret_encrypted"))
    oidc.pop("client_secret_encrypted", None)
    data["oidc"] = oidc
    return data
