"""Suno account OAuth 2.1 for the Suno MCP server, as the MCP authorization spec asks for it.

Discovery (RFC 9728 protected resource metadata, then RFC 8414 server metadata), dynamic client
registration (RFC 7591), authorization code with PKCE S256, resource indicators (RFC 8707) and
token refresh. Tokens are stored encrypted in ``ServerSettings.audio_settings``.

The PKCE verifier travels in the OAuth ``state`` only encrypted: the state passes through the
browser and Suno, the verifier must not.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlencode, urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.audio_settings import SUNO_TOKEN_FIELDS, normalize_audio_settings
from backend.core.global_settings import get_server_settings_for_update
from backend.core.oauth_common import (
    decode_internal_jwt,
    pkce_s256,
    random_token,
    sign_internal_jwt,
)
from backend.core.security import encryption_util

logger = logging.getLogger(__name__)

DEFAULT_SUNO_MCP_URL = "https://api.suno.com/mcp"

# Used only when discovery finds no metadata (the endpoints the first integration used).
SUNO_AUTH_SERVER = "https://studio-api-prod.suno.com/api/v2/external/oauth"
SUNO_AUTHORIZATION_ENDPOINT = f"{SUNO_AUTH_SERVER}/authorize/"
SUNO_TOKEN_ENDPOINT = f"{SUNO_AUTH_SERVER}/token/"
SUNO_REGISTRATION_ENDPOINT = f"{SUNO_AUTH_SERVER}/register/"

SUNO_DEFAULT_SCOPES = (
    "api:v0 credits:spend download library:read library:search library:write "
    "offline_access profile:read"
)
STATE_TTL_SECONDS = 600
REFRESH_MARGIN_SECONDS = 60

_refresh_lock = asyncio.Lock()


class SunoAuthError(ValueError):
    """The Suno MCP server refused the token (HTTP 401)."""


@dataclass(frozen=True)
class SunoOAuthEndpoints:
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: Optional[str]
    scope: str = SUNO_DEFAULT_SCOPES


FALLBACK_ENDPOINTS = SunoOAuthEndpoints(
    authorization_endpoint=SUNO_AUTHORIZATION_ENDPOINT,
    token_endpoint=SUNO_TOKEN_ENDPOINT,
    registration_endpoint=SUNO_REGISTRATION_ENDPOINT,
)


def _https(url: Any) -> Optional[str]:
    if isinstance(url, str) and urlparse(url).scheme == "https" and urlparse(url).netloc:
        return url
    return None


async def _get_json(client: httpx.AsyncClient, url: str) -> Optional[dict[str, Any]]:
    try:
        response = await client.get(url, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        logger.debug("Suno OAuth discovery request %s failed: %s", url, exc)
        return None
    if response.is_error:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _well_known_urls(url: str, suffix: str) -> list[str]:
    """RFC 8414 / 9728 locations: path-inserted first, then the origin root."""
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    path = parsed.path.rstrip("/")
    urls = [f"{origin}/.well-known/{suffix}{path}"] if path else []
    urls.append(f"{origin}/.well-known/{suffix}")
    return urls


async def _protected_resource(
    client: httpx.AsyncClient, mcp_url: str
) -> tuple[Optional[str], Optional[str]]:
    """RFC 9728: the authorization server (issuer) and scopes of the MCP resource."""
    for url in _well_known_urls(mcp_url, "oauth-protected-resource"):
        resource = await _get_json(client, url)
        if not resource:
            continue
        servers = resource.get("authorization_servers") or []
        supported = resource.get("scopes_supported")
        scopes = " ".join(str(s) for s in supported) if isinstance(supported, list) else None
        return (_https(servers[0]) if servers else None), (scopes or None)
    return None, None


def _endpoints_from_metadata(
    meta: dict[str, Any], scopes: Optional[str]
) -> Optional[SunoOAuthEndpoints]:
    authorize = _https(meta.get("authorization_endpoint"))
    token = _https(meta.get("token_endpoint"))
    if not authorize or not token:
        return None
    methods = meta.get("code_challenge_methods_supported")
    if isinstance(methods, list) and methods and "S256" not in methods:
        raise ValueError("Suno's OAuth server does not support PKCE S256.")
    return SunoOAuthEndpoints(
        authorization_endpoint=authorize,
        token_endpoint=token,
        registration_endpoint=_https(meta.get("registration_endpoint")),
        scope=scopes or SUNO_DEFAULT_SCOPES,
    )


async def discover_suno_oauth(client: httpx.AsyncClient, mcp_url: str) -> SunoOAuthEndpoints:
    """Find Suno's OAuth endpoints from the MCP server's metadata; constants as fallback."""
    issuer, scopes = await _protected_resource(client, mcp_url)
    candidates = (
        [
            *_well_known_urls(issuer, "oauth-authorization-server"),
            *_well_known_urls(issuer, "openid-configuration"),
        ]
        if issuer
        else []
    )
    for url in candidates:
        meta = await _get_json(client, url)
        endpoints = _endpoints_from_metadata(meta, scopes) if meta else None
        if endpoints:
            return endpoints
    logger.info("Suno OAuth discovery found no metadata; using the known Suno endpoints.")
    return FALLBACK_ENDPOINTS


async def register_suno_client(
    client: httpx.AsyncClient,
    redirect_uri: str,
    client_name: str = "TaleWeaver",
    registration_endpoint: str = SUNO_REGISTRATION_ENDPOINT,
    scope: str = SUNO_DEFAULT_SCOPES,
) -> str:
    """Register a public OAuth client via RFC 7591 and return its ``client_id``."""
    response = await client.post(
        registration_endpoint,
        json={
            "client_name": client_name,
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "scope": scope,
        },
        headers={"Content-Type": "application/json"},
    )
    if response.is_error:
        raise ValueError(
            f"Failed to register an OAuth client with Suno (HTTP {response.status_code}): "
            f"{response.text[:200]}"
        )
    client_id = response.json().get("client_id")
    if not client_id:
        raise ValueError("Suno client registration did not return a client_id.")
    return str(client_id)


def build_suno_authorize_url(
    redirect_uri: str,
    client_id: str,
    *,
    resource: str = DEFAULT_SUNO_MCP_URL,
    endpoints: SunoOAuthEndpoints = FALLBACK_ENDPOINTS,
) -> tuple[str, str]:
    """Return the authorization URL and its signed state (PKCE verifier encrypted inside)."""
    verifier = random_token(48)
    now = int(time.time())
    state = sign_internal_jwt(
        {
            "iat": now,
            "exp": now + STATE_TTL_SECONDS,
            "purpose": "suno_oauth",
            "verifier_enc": encryption_util.encrypt_key(verifier),
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "resource": resource,
            "token_endpoint": endpoints.token_endpoint,
        }
    )
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": endpoints.scope,
        "code_challenge": pkce_s256(verifier),
        "code_challenge_method": "S256",
        "state": state,
        "resource": resource,
    }
    separator = "&" if "?" in endpoints.authorization_endpoint else "?"
    return f"{endpoints.authorization_endpoint}{separator}{urlencode(params)}", state


def decode_suno_state(state: str) -> dict[str, Any]:
    """Validate the signed state and return it with the decrypted ``verifier``."""
    data = decode_internal_jwt(state)
    if data.get("purpose") != "suno_oauth" or not data.get("verifier_enc"):
        raise ValueError("Not a Suno OAuth state.")
    data["verifier"] = encryption_util.decrypt_key(str(data["verifier_enc"]))
    return data


async def _token_request(
    client: httpx.AsyncClient, token_endpoint: str, form: dict[str, str], what: str
) -> dict[str, Any]:
    response = await client.post(
        token_endpoint,
        data=form,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    if response.is_error:
        raise ValueError(f"Suno {what} failed (HTTP {response.status_code}): {response.text[:200]}")
    data = response.json()
    if not isinstance(data, dict) or not data.get("access_token"):
        raise ValueError(f"Suno {what} returned no access token.")
    return data


async def exchange_suno_code(
    client: httpx.AsyncClient,
    *,
    code: str,
    verifier: str,
    redirect_uri: str,
    client_id: str,
    resource: str = DEFAULT_SUNO_MCP_URL,
    token_endpoint: str = SUNO_TOKEN_ENDPOINT,
) -> dict[str, Any]:
    """Exchange the authorization code for access and refresh tokens."""
    return await _token_request(
        client,
        token_endpoint,
        {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
            "resource": resource,
        },
        "token exchange",
    )


async def refresh_suno_token(
    client: httpx.AsyncClient,
    *,
    refresh_token: str,
    client_id: str,
    resource: str = DEFAULT_SUNO_MCP_URL,
    token_endpoint: str = SUNO_TOKEN_ENDPOINT,
) -> dict[str, Any]:
    """Get a new access token (and possibly a rotated refresh token)."""
    return await _token_request(
        client,
        token_endpoint,
        {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": refresh_token,
            "resource": resource,
        },
        "token refresh",
    )


def token_fields(tokens: dict[str, Any], previous_refresh: Optional[str] = None) -> dict[str, Any]:
    """Encrypted settings fields for a token response (keeps the old refresh token if none)."""
    refresh = tokens.get("refresh_token") or previous_refresh
    expires_in = tokens.get("expires_in")
    return {
        "suno_access_token_encrypted": encryption_util.encrypt_key(str(tokens["access_token"])),
        "suno_refresh_token_encrypted": encryption_util.encrypt_key(str(refresh))
        if refresh
        else None,
        "suno_token_expires_at": time.time() + float(expires_in) if expires_in else None,
    }


def _decrypt(value: Any) -> Optional[str]:
    if not value:
        return None
    try:
        return encryption_util.decrypt_key(str(value)) or None
    except ValueError:
        logger.warning("Failed to decrypt a stored Suno token.")
        return None


def _fresh_access(settings: dict[str, Any]) -> Optional[str]:
    expires_at = settings.get("suno_token_expires_at")
    if expires_at is not None and float(expires_at) <= time.time() + REFRESH_MARGIN_SECONDS:
        return None
    return _decrypt(settings.get("suno_access_token_encrypted"))


async def _refresh_and_store(db: AsyncSession, stale_access: Optional[str]) -> Optional[str]:
    """Refresh with the newest stored refresh token and store the result (under the lock)."""
    server = await get_server_settings_for_update(db)
    current = normalize_audio_settings(server.audio_settings)
    access = _fresh_access(current)
    if access and access != stale_access:
        return access  # another render refreshed meanwhile
    refresh = _decrypt(current.get("suno_refresh_token_encrypted"))
    client_id = current.get("suno_client_id")
    if not refresh or not client_id:
        return None
    async with httpx.AsyncClient(timeout=30) as client:
        tokens = await refresh_suno_token(
            client,
            refresh_token=refresh,
            client_id=str(client_id),
            resource=str(current.get("suno_url") or DEFAULT_SUNO_MCP_URL),
            token_endpoint=str(current.get("suno_token_endpoint") or SUNO_TOKEN_ENDPOINT),
        )
    current.update(token_fields(tokens, previous_refresh=refresh))
    server.audio_settings = current
    await db.commit()
    return str(tokens["access_token"])


async def get_valid_suno_token(
    settings: dict[str, Any],
    db: Optional[AsyncSession] = None,
    *,
    force_refresh: bool = False,
) -> Optional[str]:
    """A usable Suno access token; refreshes and stores it when it expires (or is refused).

    Suno may rotate refresh tokens, so a refresh is always written back to the database (a
    session of its own when ``db`` is None) and serialized, so parallel renders do not burn
    the same refresh token twice.
    """
    if not force_refresh:
        access = _fresh_access(settings)
        if access:
            return access
    if not settings.get("suno_refresh_token_encrypted"):
        return None if force_refresh else _decrypt(settings.get("suno_access_token_encrypted"))

    stale = _decrypt(settings.get("suno_access_token_encrypted")) if force_refresh else None
    async with _refresh_lock:
        try:
            if db is not None:
                return await _refresh_and_store(db, stale)
            from backend.core.database import AsyncSessionLocal

            async with AsyncSessionLocal() as own_db:
                return await _refresh_and_store(own_db, stale)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Suno token refresh failed: %s", exc)
            return None


def cleared_token_fields() -> dict[str, Any]:
    return dict.fromkeys(SUNO_TOKEN_FIELDS)
