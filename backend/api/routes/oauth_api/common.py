"""Shared helpers for OAuth authorization and app OIDC login endpoints."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import secrets
import socket
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth_settings import normalize_auth_settings
from backend.core.config import settings
from backend.core.global_settings import read_server_settings
from backend.core.oauth_common import fetch_json
from backend.models.oauth_client import OAuthClient

SCOPES_SUPPORTED = ["openid", "profile", "email", "mcp:read", "mcp:write"]
CLIENT_AUTH_NONE = "none"
_MCP_SCOPE_FALLBACK = {"read_adventures", "read_sessions", "diagnostics"}


def base_url(request: Request) -> str:
    """Return the externally visible base URL for this server."""
    configured = str(getattr(settings, "PUBLIC_BASE_URL", "") or "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def canonical_resource(request: Request) -> str:
    """Return the canonical MCP resource identifier for this server."""
    return f"{base_url(request)}/mcp"


def is_safe_redirect_path(value: str | None) -> str:
    """Allow only same-origin relative paths for post-login redirects."""
    if not value or not isinstance(value, str):
        return "/"
    value = value.strip()
    if not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return "/"
    if "://" in value or "\n" in value or "\r" in value:
        return "/"
    return value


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


def _is_disallowed_address(address: ipaddress._BaseAddress) -> bool:
    return bool(
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def _host_is_public(hostname: str) -> bool:
    """Resolve a hostname and reject any disallowed target address."""
    try:
        ip = ipaddress.ip_address(hostname)
        return not _is_disallowed_address(ip)
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        sockaddr = info[4]
        ip_text = sockaddr[0]
        try:
            address = ipaddress.ip_address(ip_text.split("%", 1)[0])
        except ValueError:
            return False
        if _is_disallowed_address(address):
            return False
    return True


def is_public_https_url(value: str) -> bool:
    """Reject non-HTTPS, local/private, or fragment-bearing CIMD URLs."""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.fragment or parsed.username:
        return False
    hostname = parsed.hostname or ""
    if not hostname or hostname.lower() == "localhost" or hostname.endswith(".local"):
        return False
    return _host_is_public(hostname)


def _valid_redirect_uri(uri: str) -> bool:
    parsed = urlparse(uri)
    if parsed.fragment:
        return False
    if parsed.scheme == "https":
        return _host_is_public(parsed.hostname or "")
    if parsed.scheme == "http":
        host = (parsed.hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"}
    return False


async def get_client(db: AsyncSession, client_id: str) -> OAuthClient | None:  # noqa: PLR0911
    """Resolve a registered client or a Client ID Metadata Document."""
    row = (
        await db.execute(select(OAuthClient).where(OAuthClient.client_id == client_id))
    ).scalar_one_or_none()
    if row is not None:
        return row
    if not is_public_https_url(client_id):
        return None
    try:
        document = await fetch_json(
            client_id, follow_redirects=False, max_bytes=65536, cache_ttl=300
        )
    except Exception:
        return None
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
