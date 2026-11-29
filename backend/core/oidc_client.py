"""External OIDC login helpers: discovery-driven requests and identity linking."""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx
import jwt
from jwt.algorithms import ECAlgorithm, RSAAlgorithm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.oauth_common import build_url
from backend.models.external_identity import ExternalIdentity
from backend.models.user import User


def pick_claim(claims: dict[str, Any], *keys: str) -> Optional[str]:
    """Return the first non-empty string claim from ``keys``."""
    for key in keys:
        value = claims.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def build_authorization_url(
    *,
    base_url: str,
    oidc: dict[str, Any],
    meta: dict[str, Any],
    state: str,
    nonce: str,
    challenge: str,
) -> str:
    """Build the external provider authorization URL with PKCE S256."""
    auth_endpoint = meta.get("authorization_endpoint")
    if not auth_endpoint:
        raise ValueError("OIDC metadata missing authorization_endpoint")
    scopes = oidc.get("scopes") or ["openid", "profile", "email"]
    return build_url(
        str(auth_endpoint),
        {
            "response_type": "code",
            "client_id": oidc.get("client_id"),
            "redirect_uri": f"{base_url}/api/auth/oidc/callback",
            "scope": " ".join(scopes),
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )


async def exchange_code(
    *,
    token_endpoint: str,
    client_id: str,
    client_secret: Optional[str],
    code: str,
    redirect_uri: str,
    verifier: str,
) -> dict[str, Any]:
    """Redeem an authorization code at the external token endpoint."""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
        "code_verifier": verifier,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.post(
            str(token_endpoint), data=data, headers={"Accept": "application/json"}
        )
    if res.status_code >= 400:
        raise ValueError(f"OIDC token exchange failed: {res.text[:200]}")
    token_data = res.json()
    if not isinstance(token_data, dict):
        raise ValueError("OIDC token response was not a JSON object")
    return token_data


async def _fetch_jwks(jwks_uri: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(str(jwks_uri), headers={"Accept": "application/json"})
    res.raise_for_status()
    data = res.json()
    if not isinstance(data, dict):
        raise ValueError("OIDC JWKS response was not a JSON object")
    return data


def _key_for_token(jwks: dict[str, Any], header: dict[str, Any]) -> Any:
    kid = header.get("kid")
    keys = jwks.get("keys") or []
    key_data = next((key for key in keys if not kid or key.get("kid") == kid), None)
    if key_data is None:
        raise ValueError("No matching JWKS key")
    algorithm = str(header.get("alg") or "RS256")
    if algorithm.startswith(("RS", "PS")):
        return RSAAlgorithm.from_jwk(json.dumps(key_data))
    if algorithm.startswith("ES"):
        return ECAlgorithm.from_jwk(json.dumps(key_data))
    raise ValueError(f"Unsupported id_token algorithm: {algorithm}")


async def verify_id_token(
    *,
    id_token: str,
    meta: dict[str, Any],
    client_id: str,
    nonce: Optional[str],
) -> dict[str, Any]:
    """Verify an external ID token against provider metadata and PKCE state."""
    header = jwt.get_unverified_header(id_token)
    jwks_uri = meta.get("jwks_uri")
    if not jwks_uri:
        claims = jwt.decode(id_token, options={"verify_signature": False, "verify_aud": False})
    else:
        jwks = await _fetch_jwks(str(jwks_uri))
        key = _key_for_token(jwks, header)
        algorithm = str(header.get("alg") or "RS256")
        decode_kwargs: dict[str, Any] = {
            "algorithms": [algorithm],
            "audience": client_id,
            "options": {"verify_at_hash": False},
        }
        if meta.get("issuer"):
            decode_kwargs["issuer"] = str(meta["issuer"])
        claims = jwt.decode(id_token, key=key, **decode_kwargs)
    if not isinstance(claims, dict):
        raise ValueError("id_token claims were not a JSON object")
    if claims.get("nonce") and claims.get("nonce") != nonce:
        raise ValueError("OIDC nonce mismatch")
    return claims


async def fetch_userinfo(access_token: str, meta: dict[str, Any]) -> dict[str, Any]:
    """Fetch userinfo claims when the provider did not return an ID token."""
    endpoint = meta.get("userinfo_endpoint")
    if not endpoint:
        return {}
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(str(endpoint), headers={"Authorization": f"Bearer {access_token}"})
    if res.status_code >= 400:
        return {}
    data = res.json()
    return data if isinstance(data, dict) else {}


async def link_or_create_user(
    db: AsyncSession,
    claims: dict[str, Any],
    issuer: str,
    oidc: dict[str, Any],
) -> User:
    """Return the linked user, provisionally creating a passwordless one when needed."""
    subject = str(claims.get("sub") or "")
    if not subject:
        raise ValueError("OIDC user missing subject")
    ext = (
        await db.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.issuer == issuer, ExternalIdentity.subject == subject
            )
        )
    ).scalar_one_or_none()
    if ext is not None:
        user = await db.get(User, ext.user_id)
        if user is not None:
            return user

    username = (
        pick_claim(
            claims,
            str(oidc.get("username_claim") or "preferred_username"),
            "preferred_username",
            "email",
            "name",
        )
        or f"oidc_{subject[:12]}"
    )
    base_username = "".join(ch for ch in username if ch.isalnum() or ch in "._- ")[:50].strip()
    base_username = base_username or f"oidc_{subject[:12]}"
    candidate = base_username
    index = 1
    while (await db.execute(select(User.id).where(User.username == candidate))).first() is not None:
        suffix = f"-{index}"
        candidate = f"{base_username[: max(1, 50 - len(suffix))]}{suffix}"
        index += 1
    user = User(username=candidate, hashed_password=None, role="user")
    db.add(user)
    await db.flush()
    db.add(
        ExternalIdentity(
            provider="oidc",
            issuer=issuer,
            subject=subject,
            email=pick_claim(claims, str(oidc.get("email_claim") or "email"), "email"),
            name=pick_claim(claims, str(oidc.get("name_claim") or "name"), "name"),
            username_hint=candidate,
            user_id=user.id,
        )
    )
    return user
