"""Shared helpers for OAuth authorization and app OIDC login endpoints."""

from __future__ import annotations

import base64
import hashlib
import secrets
from typing import Any, Optional
from urllib.parse import unquote, urlparse, urlsplit

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth_settings import normalize_auth_settings
from backend.core.global_settings import read_server_settings
from backend.core.oauth_common import fetch_public_json
from backend.core.public_url import canonical_mcp_resource, public_base_url
from backend.models.oauth_client import OAuthClient

INTERNAL_SCOPES_SUPPORTED = ["openid", "profile", "email"]
MCP_SCOPES_SUPPORTED = ["mcp:read", "mcp:write"]
SCOPES_SUPPORTED = [*INTERNAL_SCOPES_SUPPORTED, *MCP_SCOPES_SUPPORTED]
CLIENT_AUTH_NONE = "none"
_DANGEROUS_REDIRECT_SCHEMES = {"javascript", "data", "file", "vbscript", "blob", "about"}


def base_url(request: Request) -> str:
    """Return the externally visible base URL for this server."""
    return public_base_url(request)


def canonical_resource(request: Request) -> str:
    """Return the canonical MCP resource identifier for this server."""
    return canonical_mcp_resource(request)


def _has_control_characters(value: str) -> bool:
    return any(ord(char) < 0x20 or ord(char) == 0x7F for char in value)


def _is_unsafe_redirect_candidate(value: str) -> bool:
    if not value.startswith("/") or value.startswith("//"):
        return True
    if "\\" in value or _has_control_characters(value):
        return True
    parsed = urlsplit(value)
    return bool(parsed.scheme or parsed.netloc)


def is_safe_redirect_path(value: str | None) -> str:
    """Allow only same-origin relative paths for post-login redirects.

    Checks both the raw and percent-decoded value so encoded control
    characters, backslashes, and encoded slashes cannot turn a relative
    path into a protocol-relative redirect.
    """
    if not value or not isinstance(value, str):
        return "/"
    candidate = value.strip()
    if not candidate.startswith("/"):
        return "/"
    if _is_unsafe_redirect_candidate(candidate):
        return "/"
    if _is_unsafe_redirect_candidate(unquote(candidate)):
        return "/"
    return candidate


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


def _valid_redirect_uri(uri: str) -> bool:
    """Validate a client redirect target.

    The redirect URI is only used as a browser redirect target and is never
    fetched, so private network addresses are fine (self-hosted clients).
    RFC 8252 private-use schemes used by native and mobile apps are accepted
    as well, including reverse-DNS names such as
    ``io.github.jschm42.taleweaver:/oauth/callback``.
    """
    parsed = urlparse(uri)
    if parsed.fragment or not parsed.scheme or parsed.username or parsed.password:
        return False
    scheme = parsed.scheme.lower()
    if scheme in _DANGEROUS_REDIRECT_SCHEMES:
        return False
    if scheme == "https":
        return bool(parsed.hostname)
    if scheme == "http":
        host = (parsed.hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"}
    # Private-use scheme for a native app, e.g. cursor://... or the
    # reverse-DNS io.github.jschm42.taleweaver:/oauth/callback.
    return bool(parsed.netloc or parsed.path)


def _client_from_document(client_id: str, document: dict[str, Any]) -> OAuthClient | None:
    if str(document.get("client_id") or "") != client_id:
        return None
    redirect_uris = document.get("redirect_uris")
    if not isinstance(redirect_uris, list) or not redirect_uris:
        return None
    if not all(isinstance(u, str) and _valid_redirect_uri(u) for u in redirect_uris):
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


async def _client_from_metadata_document(client_id: str) -> OAuthClient | None:
    try:
        document = await fetch_public_json(client_id, max_bytes=65_536, cache_ttl=300)
    except Exception:
        return None
    return _client_from_document(client_id, document)


async def get_client(db: AsyncSession, client_id: str) -> OAuthClient | None:
    """Resolve a registered client or a Client ID Metadata Document."""
    row = (
        await db.execute(select(OAuthClient).where(OAuthClient.client_id == client_id))
    ).scalar_one_or_none()
    if row is not None:
        return row
    return await _client_from_metadata_document(client_id)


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
