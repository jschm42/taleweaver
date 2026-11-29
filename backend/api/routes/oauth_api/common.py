"""Shared helpers for OAuth authorization and app OIDC login endpoints."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import secrets
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth_settings import normalize_auth_settings
from backend.core.global_settings import read_server_settings
from backend.core.oauth_common import fetch_json
from backend.models.oauth_client import OAuthClient

SCOPES_SUPPORTED = ["openid", "profile", "email", "mcp:read", "mcp:write"]
CLIENT_AUTH_NONE = "none"


def base_url(request: Request) -> str:
    """Return the externally visible base URL for this request."""
    return str(request.base_url).rstrip("/")


def canonical_resource(request: Request) -> str:
    """Return the canonical MCP resource identifier for this server."""
    return f"{base_url(request)}/mcp"


def validate_resource(raw: Optional[str], canonical: str) -> str:
    """Validate an RFC 8707 resource identifier, tolerating legacy clients."""
    if not raw:
        return canonical
    if raw.rstrip("/") != canonical.rstrip("/"):
        raise HTTPException(status_code=400, detail="invalid_target")
    return canonical


async def auth_settings(db: AsyncSession) -> dict[str, Any]:
    """Read and normalize server-wide authentication settings."""
    server = await read_server_settings(db)
    return normalize_auth_settings(server.auth_settings)


def is_public_https_url(value: str) -> bool:
    """Reject non-HTTPS and private-address client metadata document URLs."""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.fragment:
        return False
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError:
        return True
    return not address.is_private


async def get_client(db: AsyncSession, client_id: str) -> OAuthClient | None:
    """Resolve a registered client or a Client ID Metadata Document."""
    row = (
        await db.execute(select(OAuthClient).where(OAuthClient.client_id == client_id))
    ).scalar_one_or_none()
    if row is not None:
        return row
    if not is_public_https_url(client_id):
        return None
    try:
        document = await fetch_json(client_id)
    except Exception:
        return None
    if str(document.get("client_id") or "") != client_id:
        return None
    redirect_uris = document.get("redirect_uris")
    if not isinstance(redirect_uris, list) or not redirect_uris:
        return None
    return OAuthClient(
        client_id=client_id,
        client_name=str(document.get("client_name") or "MCP Client")[:200],
        redirect_uris=[str(uri) for uri in redirect_uris],
        grant_types=document.get("grant_types") or ["authorization_code", "refresh_token"],
        response_types=document.get("response_types") or ["code"],
        scope=str(document.get("scope") or " ".join(SCOPES_SUPPORTED)),
        token_endpoint_auth_method=CLIENT_AUTH_NONE,
        is_confidential=False,
        is_dynamic=False,
    )


def client_secret_ok(client: OAuthClient, secret: Optional[str]) -> bool:
    """Compare a client secret in constant time."""
    if not client.is_confidential:
        return True
    if not secret or not client.client_secret_hash:
        return False
    digest = hashlib.sha256(secret.encode()).hexdigest()
    return secrets.compare_digest(digest, client.client_secret_hash)


def extract_client_auth(
    request: Request, form: dict[str, Any]
) -> tuple[Optional[str], Optional[str]]:
    """Read client credentials from the form body or HTTP Basic header."""
    client_id = form.get("client_id")
    client_secret = form.get("client_secret")
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("basic "):
        try:
            raw = base64.b64decode(auth.split(" ", 1)[1]).decode("utf-8")
            cid, secret = raw.split(":", 1)
            client_id = client_id or cid
            client_secret = client_secret or secret
        except (ValueError, UnicodeDecodeError):
            pass
    return (str(client_id) if client_id else None, str(client_secret) if client_secret else None)
