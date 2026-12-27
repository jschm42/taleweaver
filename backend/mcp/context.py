"""Authentication, acting-user hydration, and feature-scope enforcement for MCP requests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth_settings import normalize_auth_settings
from backend.core.global_settings import apply_global_settings, read_server_settings
from backend.core.mcp_oauth import (
    external_oauth_config,
    validate_external_oauth_token,
    validate_internal_oauth_token,
)
from backend.core.mcp_settings import (
    McpFeature,
    effective_mcp_features,
    hash_mcp_token,
    normalize_mcp_settings,
    token_status,
    verify_mcp_token_hash,
)
from backend.core.public_url import (
    canonical_mcp_resource,
    protected_resource_metadata_url,
    public_base_url,
)
from backend.models.base import utc_now
from backend.models.mcp_token import McpToken
from backend.models.user import User


class McpPermissionError(Exception):
    """Raised when an MCP token lacks permission for a requested tool, resource, or prompt."""


@dataclass
class McpRequestContext:
    """Resolved request context bound to an authenticated MCP token and acting user."""

    db: AsyncSession
    user: User
    token: McpToken | None
    settings: dict[str, Any]
    effective_features: set[str]
    auth_method: str = "static_token"
    oauth_scopes: set[str] | None = None

    @property
    def can_access_all_users(self) -> bool:
        return bool(self.settings.get("allow_cross_user_access")) and self.user.role == "admin"

    @property
    def scoped_owner_id(self) -> Optional[str]:
        return None if self.can_access_all_users else self.user.id

    def has_feature(self, feature: McpFeature) -> bool:
        return feature in self.effective_features

    def require_feature(self, feature: McpFeature) -> None:
        if not self.has_feature(feature):
            raise McpPermissionError(
                f"Feature '{feature}' is not enabled for this server or token."
            )

    def require_destructive(self) -> None:
        self.require_feature("edit_adventures")
        if not self.settings.get("allow_destructive"):
            raise McpPermissionError(
                "Destructive template deletion is disabled in server MCP settings."
            )


def _mcp_resource_urls(request: Request | None) -> tuple[str | None, str | None]:
    """Return the public issuer and canonical MCP resource for this request.

    Both must match what the internal OAuth server puts into ``iss``/``aud``,
    otherwise proxied deployments reject their own tokens.
    """
    if request is None:
        return None, None
    return public_base_url(request), canonical_mcp_resource(request)


def mcp_oauth_advertised(auth_cfg: dict[str, Any]) -> bool:
    """Whether ``/mcp`` points clients at OAuth metadata.

    Same rule as ``/.well-known/oauth-protected-resource``: internal OAuth is on,
    or external OAuth has issuer and audience. Otherwise a 401 must not send
    clients into an OAuth discovery that can only fail.
    """
    internal = bool((auth_cfg.get("mcp_oauth") or {}).get("internal_enabled"))
    return internal or external_oauth_config(auth_cfg) is not None


def _www_authenticate(
    request: Request | None,
    *,
    advertise_oauth: bool = True,
    error: str | None = None,
    description: str | None = None,
) -> dict[str, str]:
    parts: list[str] = []
    if request is not None and advertise_oauth:
        metadata_url = protected_resource_metadata_url(request)
        parts.append(f'resource_metadata="{metadata_url}"')
        parts.append('scope="mcp:read"')
        parts.append(f'resource="{canonical_mcp_resource(request)}"')
    if error:
        parts.append(f'error="{error}"')
    if description:
        safe = description.replace('"', "'")
        parts.append(f'error_description="{safe}"')
    # RFC6750: params comma-separated; keep simple.
    if parts:
        return {"WWW-Authenticate": "Bearer " + ", ".join(parts)}
    return {"WWW-Authenticate": "Bearer"}


def _extract_bearer(
    auth_header: Optional[str], request: Request | None = None, *, advertise_oauth: bool = True
) -> str:
    if not auth_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer token.",
            headers=_www_authenticate(request, advertise_oauth=advertise_oauth),
        )
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header; expected Bearer token.",
            headers=_www_authenticate(
                request, advertise_oauth=advertise_oauth, error="invalid_request"
            ),
        )
    return token.strip()


_SCOPE_FEATURE_MAP = {
    "mcp:read": {"read_adventures", "read_sessions", "diagnostics"},
    "mcp:write": {
        "edit_adventures",
        "generate_adventures",
        "generate_media",
        "play_adventures",
    },
}
_MCP_READ_FALLBACK = {"read_adventures", "read_sessions", "diagnostics"}


def _scoped_features(effective: set[str], scopes: set[str]) -> set[str]:
    """Intersect effective features with OAuth scopes.

    Tokens with no recognized MCP scope get at most read-only access.
    """
    scoped: set[str] = set()
    for scope, feats in _SCOPE_FEATURE_MAP.items():
        if scope in scopes:
            scoped |= feats
    if not scoped:
        scoped = _MCP_READ_FALLBACK & effective
    return effective & scoped


async def _authenticate_static_token(
    db: AsyncSession,
    request: Request | None,
    raw_token: str,
    mcp_cfg: dict[str, Any],
    advertise_oauth: bool = True,
) -> McpRequestContext | None:
    """Authenticate a legacy static MCP token."""
    invalid = _www_authenticate(request, advertise_oauth=advertise_oauth, error="invalid_token")
    token_hash = hash_mcp_token(raw_token)
    row = (
        await db.execute(select(McpToken).where(McpToken.token_hash == token_hash))
    ).scalar_one_or_none()
    if row is None or not verify_mcp_token_hash(raw_token, row.token_hash):
        return None
    if token_status(row.revoked_at, row.expires_at) != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="MCP access token is revoked or expired.",
            headers=invalid,
        )
    acting_user = await db.get(User, row.user_id)
    if acting_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acting user for MCP token no longer exists.",
            headers=invalid,
        )
    # Deactivated (or not yet approved) accounts lose MCP access like their login tokens.
    if acting_user.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acting user for MCP token is deactivated.",
            headers=invalid,
        )

    await apply_global_settings(db, acting_user)
    row.last_used_at = utc_now()
    await db.commit()
    effective = effective_mcp_features(mcp_cfg, row.allowed_features)
    return McpRequestContext(
        db=db,
        user=acting_user,
        token=row,
        settings=mcp_cfg,
        effective_features=effective,
        auth_method="static_token",
    )


async def _authenticate_oauth_token(
    db: AsyncSession,
    request: Request | None,
    raw_token: str,
    mcp_cfg: dict[str, Any],
    auth_cfg: dict[str, Any],
) -> McpRequestContext | None:
    """Authenticate internal or external OAuth/OIDC access tokens."""
    mcp_oauth = auth_cfg.get("mcp_oauth") or {}
    issuer, resource = _mcp_resource_urls(request)
    if mcp_oauth.get("internal_enabled"):
        principal = await validate_internal_oauth_token(
            db, raw_token, expected_resource=resource, expected_issuer=issuer
        )
        if principal is not None:
            await apply_global_settings(db, principal.user)
            effective = _scoped_features(effective_mcp_features(mcp_cfg, None), principal.scopes)
            return McpRequestContext(
                db=db,
                user=principal.user,
                token=None,
                settings=mcp_cfg,
                effective_features=effective,
                auth_method="oauth_internal",
                oauth_scopes=principal.scopes,
            )
    if mcp_oauth.get("external_enabled"):
        principal = await validate_external_oauth_token(db, raw_token, auth_cfg)
        if principal is not None:
            await apply_global_settings(db, principal.user)
            effective = _scoped_features(effective_mcp_features(mcp_cfg, None), principal.scopes)
            return McpRequestContext(
                db=db,
                user=principal.user,
                token=None,
                settings=mcp_cfg,
                effective_features=effective,
                auth_method="oauth_external",
                oauth_scopes=principal.scopes,
            )
    return None


async def authenticate_mcp_request(
    db: AsyncSession,
    auth_header_or_request: Request | Optional[str],
    maybe_auth_header: Optional[str] = None,
) -> McpRequestContext:
    """Validate server enablement and authenticate MCP bearer token."""
    if isinstance(auth_header_or_request, Request):
        request = auth_header_or_request
        auth_header = (
            maybe_auth_header
            if maybe_auth_header is not None
            else request.headers.get("authorization")
        )
    else:
        request = None
        auth_header = auth_header_or_request

    server = await read_server_settings(db)
    mcp_cfg = normalize_mcp_settings(server.mcp_settings)
    auth_cfg = normalize_auth_settings(getattr(server, "auth_settings", None))
    if not mcp_cfg["enabled"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MCP endpoint is disabled by the server administrator.",
        )

    advertise = mcp_oauth_advertised(auth_cfg)
    raw_token = _extract_bearer(auth_header, request, advertise_oauth=advertise)
    static_ctx = await _authenticate_static_token(db, request, raw_token, mcp_cfg, advertise)
    if static_ctx is not None:
        return static_ctx
    oauth_ctx = await _authenticate_oauth_token(db, request, raw_token, mcp_cfg, auth_cfg)
    if oauth_ctx is not None:
        return oauth_ctx

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid MCP access token.",
        headers=_www_authenticate(request, advertise_oauth=advertise, error="invalid_token"),
    )
