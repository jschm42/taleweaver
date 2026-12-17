"""OAuth token validation for MCP endpoint (internal and external issuers)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from jwt import PyJWK
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.external_identity import create_linked_user, resolve_linked_user
from backend.core.mcp_settings import normalize_utc
from backend.core.oauth_common import (
    discover_oauth_authorization_server,
    normalize_issuer,
    sha256_hex,
    utc_now,
)
from backend.core.oauth_keys import decode_oauth_jwt
from backend.models.oauth_key import OAuthSigningKey
from backend.models.oauth_session import OAuthToken
from backend.models.user import User

_JWKS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_JWKS_TTL = 300
_META_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_META_TTL = 300
ACCESS_TOKEN_KIND = "access"  # noqa: S105 - OAuth token type, not a secret


@dataclass
class OAuthPrincipal:
    user: User
    scopes: set[str]
    client_id: str
    token_id: str | None = None


async def _get_jwks(url: str) -> dict[str, Any]:
    now = time.time()
    cached = _JWKS_CACHE.get(url)
    if cached and now - cached[0] < _JWKS_TTL:
        return cached[1]
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        res = await client.get(url, headers={"Accept": "application/json"})
        res.raise_for_status()
        data = res.json()
    if not isinstance(data, dict):
        return {"keys": []}
    _JWKS_CACHE[url] = (now, data)
    return data


async def _discover_meta_cached(issuer: str) -> dict[str, Any]:
    now = time.time()
    cached = _META_CACHE.get(issuer)
    if cached and now - cached[0] < _META_TTL:
        return cached[1]
    meta = await discover_oauth_authorization_server(issuer)
    _META_CACHE[issuer] = (now, meta)
    return meta


def _decode_internal_claims(
    keys: list[OAuthSigningKey],
    raw_token: str,
    *,
    expected_resource: str | None,
    expected_issuer: str | None,
) -> dict[str, Any] | None:
    """Decode and verify an internal JWT against an active signing key."""
    try:
        header = jwt.get_unverified_header(raw_token)
        kid = str(header.get("kid") or "")
        key_row = next((key for key in keys if key.kid == kid), None)
        if key_row is None:
            return None
        claims = decode_oauth_jwt(
            raw_token,
            key_row.public_jwk,
            audience=expected_resource,
            issuer=expected_issuer,
        )
    except Exception:
        return None
    if claims.get("token_type") not in (None, ACCESS_TOKEN_KIND):
        return None
    if expected_resource and claims.get("resource") not in (None, expected_resource):
        return None
    return claims


async def _resolve_internal_token_row(
    db: AsyncSession, raw_token: str, *, expected_resource: str | None
) -> OAuthToken | None:
    """Load an internal access token row, enforcing revocation and expiry."""
    row = (
        await db.execute(
            select(OAuthToken).where(
                OAuthToken.token_hash == sha256_hex(raw_token),
                OAuthToken.token_type == ACCESS_TOKEN_KIND,
            )
        )
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        return None
    exp = normalize_utc(row.expires_at)
    if exp and exp < utc_now():
        return None
    if expected_resource and row.resource not in (None, expected_resource):
        return None
    return row


async def validate_internal_oauth_token(
    db: AsyncSession,
    raw_token: str,
    *,
    expected_resource: str | None = None,
    expected_issuer: str | None = None,
) -> OAuthPrincipal | None:
    """Verify a signed internal OAuth access token and its revocation record."""
    keys = (
        (await db.execute(select(OAuthSigningKey).where(OAuthSigningKey.is_active.is_(True))))
        .scalars()
        .all()
    )
    claims = _decode_internal_claims(
        keys, raw_token, expected_resource=expected_resource, expected_issuer=expected_issuer
    )
    if claims is None:
        return None
    row = await _resolve_internal_token_row(db, raw_token, expected_resource=expected_resource)
    if row is None:
        return None
    user = await db.get(User, row.user_id)
    if user is None or user.is_active is False:
        return None
    return OAuthPrincipal(
        user=user,
        scopes=set((row.scope or "").split()),
        client_id=row.client_id,
        token_id=row.id,
    )


def external_oauth_config(auth_settings: dict[str, Any]) -> tuple[str, str] | None:
    """Return ``(issuer, audience)`` for an active external OAuth setup.

    Both fields are required: without an audience every account at the issuer
    would be accepted, so such a configuration is treated as disabled here and
    by the metadata endpoints.
    """
    cfg = auth_settings.get("mcp_oauth") or {}
    if not cfg.get("external_enabled"):
        return None
    issuer = normalize_issuer(str(cfg.get("external_issuer_url") or ""))
    audience = str(cfg.get("external_audience") or "").strip()
    if not issuer or not audience:
        return None
    return issuer, audience


def _external_client_allowed(cfg: dict[str, Any], claims: dict[str, Any]) -> bool:
    """Enforce the optional ``external_client_id`` restriction.

    Without it any other client of the same issuer could present a token that
    carries the configured audience.
    """
    expected = str(cfg.get("external_client_id") or "").strip()
    if not expected:
        return True
    presented = str(claims.get("azp") or claims.get("client_id") or "")
    return presented == expected


async def _decode_external(
    raw_token: str, cfg: dict[str, Any], issuer: str, audience: str
) -> dict[str, Any]:
    """Verify an external JWT against the issuer JWKS."""
    meta = await _discover_meta_cached(issuer)
    jwks_uri = str(cfg.get("external_jwks_url") or meta.get("jwks_uri") or "")
    if not jwks_uri:
        raise ValueError("Issuer metadata has no jwks_uri")
    jwks = await _get_jwks(jwks_uri)
    header = jwt.get_unverified_header(raw_token)
    kid = str(header.get("kid") or "")
    keys = jwks.get("keys") or []
    key_data = next((key for key in keys if not kid or key.get("kid") == kid), None)
    if key_data is None:
        raise ValueError("No matching JWKS key")
    jwk = PyJWK.from_dict(key_data)
    algorithm = jwk.algorithm_name or str(header.get("alg") or "RS256")
    return jwt.decode(
        raw_token,
        jwk.key,
        algorithms=[algorithm],
        audience=audience,
        issuer=issuer,
        options={"require": ["exp", "iss", "sub"], "verify_aud": True},
    )


async def _external_claims(raw_token: str, auth_settings: dict[str, Any]) -> dict[str, Any] | None:
    """Verify an external OAuth/OIDC JWT using discovered issuer metadata."""
    config = external_oauth_config(auth_settings)
    if config is None:
        return None
    issuer, audience = config
    cfg = auth_settings.get("mcp_oauth") or {}
    try:
        claims = await _decode_external(raw_token, cfg, issuer, audience)
    except Exception:
        return None
    if normalize_issuer(str(claims.get("iss") or "")) != issuer:
        return None
    return claims if _external_client_allowed(cfg, claims) else None


async def _provision_external_user(
    db: AsyncSession, *, issuer: str, sub: str, claims: dict[str, Any]
) -> User:
    """Create a passwordless local user for a verified external identity.

    Opt-in only: the admin enabled ``external_auto_provision``, so the account
    is active right away.
    """
    user = await create_linked_user(db, issuer=issuer, subject=sub, claims=claims, is_active=True)
    await db.commit()
    await db.refresh(user)
    return user


def _claims_scopes(claims: dict[str, Any]) -> set[str]:
    """Read scopes from OAuth `scope` or OIDC `scp` claim shapes."""
    scope_claim = claims.get("scope") or claims.get("scp") or ""
    if isinstance(scope_claim, list):
        return {str(scope) for scope in scope_claim}
    return set(str(scope_claim).split())


async def validate_external_oauth_token(
    db: AsyncSession, raw_token: str, auth_settings: dict[str, Any]
) -> OAuthPrincipal | None:
    """Validate an external JWT and resolve or conservatively provision a user."""
    claims = await _external_claims(raw_token, auth_settings)
    if claims is None:
        return None
    issuer = normalize_issuer(str(claims.get("iss") or ""))
    sub = str(claims.get("sub") or "")
    if not sub:
        return None
    user = await resolve_linked_user(db, issuer, sub)
    if user is None:
        cfg = auth_settings.get("mcp_oauth") or {}
        if not cfg.get("external_auto_provision"):
            return None
        user = await _provision_external_user(db, issuer=issuer, sub=sub, claims=claims)
    if user.is_active is False:
        return None
    return OAuthPrincipal(
        user=user,
        scopes=_claims_scopes(claims),
        client_id=str(claims.get("azp") or claims.get("client_id") or "external"),
    )
