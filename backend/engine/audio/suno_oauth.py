"""Suno OAuth 2.1 integration: dynamic client registration, PKCE authorization and token refresh."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import get_server_settings_for_update
from backend.core.oauth_common import (
    decode_internal_jwt,
    pkce_s256,
    random_token,
    sign_internal_jwt,
)
from backend.core.security import encryption_util

logger = logging.getLogger(__name__)

SUNO_AUTH_SERVER = "https://studio-api-prod.suno.com/api/v2/external/oauth"
SUNO_AUTHORIZATION_ENDPOINT = f"{SUNO_AUTH_SERVER}/authorize/"
SUNO_TOKEN_ENDPOINT = f"{SUNO_AUTH_SERVER}/token/"
SUNO_REGISTRATION_ENDPOINT = f"{SUNO_AUTH_SERVER}/register/"
SUNO_REVOCATION_ENDPOINT = f"{SUNO_AUTH_SERVER}/revoke_token/"

SUNO_DEFAULT_SCOPES = "api:v0 credits:spend download library:read library:search library:write offline_access profile:read"


async def register_suno_client(
    client: httpx.AsyncClient,
    redirect_uri: str,
    client_name: str = "TaleWeaver",
) -> str:
    """Register dynamic OAuth client via RFC 7591."""
    response = await client.post(
        SUNO_REGISTRATION_ENDPOINT,
        json={"client_name": client_name, "redirect_uris": [redirect_uri]},
        headers={"Content-Type": "application/json"},
    )
    if response.is_error:
        raise ValueError(
            f"Failed to register dynamic OAuth client with Suno (HTTP {response.status_code}): {response.text[:200]}"
        )
    data = response.json()
    client_id = data.get("client_id")
    if not client_id:
        raise ValueError("Suno client registration did not return a client_id.")
    return str(client_id)


def build_suno_authorize_url(
    redirect_uri: str,
    client_id: str,
    scope: str = SUNO_DEFAULT_SCOPES,
) -> tuple[str, str]:
    """Build the authorization URL and state token using PKCE S256."""
    verifier = random_token(48)
    challenge = pkce_s256(verifier)
    now = int(time.time())
    state = sign_internal_jwt(
        {
            "iat": now,
            "exp": now + 600,
            "verifier": verifier,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
        }
    )
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    return f"{SUNO_AUTHORIZATION_ENDPOINT}?{urlencode(params)}", state


def decode_suno_state(state: str) -> dict[str, Any]:
    """Validate and decode the signed OAuth state token."""
    return decode_internal_jwt(state)


async def exchange_suno_code(
    client: httpx.AsyncClient,
    *,
    code: str,
    verifier: str,
    redirect_uri: str,
    client_id: str,
) -> dict[str, Any]:
    """Exchange authorization code for access and refresh tokens."""
    response = await client.post(
        SUNO_TOKEN_ENDPOINT,
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.is_error:
        raise ValueError(
            f"Suno token exchange failed (HTTP {response.status_code}): {response.text[:200]}"
        )
    return response.json()


async def refresh_suno_token(
    client: httpx.AsyncClient,
    *,
    refresh_token: str,
    client_id: str,
) -> dict[str, Any]:
    """Refresh an expired Suno OAuth access token."""
    response = await client.post(
        SUNO_TOKEN_ENDPOINT,
        data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": refresh_token,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.is_error:
        raise ValueError(
            f"Suno token refresh failed (HTTP {response.status_code}): {response.text[:200]}"
        )
    return response.json()


async def get_valid_suno_token(
    settings: dict[str, Any],
    db: Optional[AsyncSession] = None,
) -> Optional[str]:
    """Return a decrypted, active Suno access token, refreshing it if needed."""
    enc_access = settings.get("suno_access_token_encrypted")
    enc_refresh = settings.get("suno_refresh_token_encrypted")
    expires_at = settings.get("suno_token_expires_at")
    client_id = settings.get("suno_client_id")

    if not enc_access and not enc_refresh:
        return None

    now = time.time()
    # If token exists and is valid for >= 60 seconds, reuse it
    if enc_access and (expires_at is None or expires_at > now + 60):
        try:
            return encryption_util.decrypt_key(enc_access)
        except Exception:
            logger.warning("Failed to decrypt stored Suno access token.")

    # Refresh expired access token if refresh token is available
    if enc_refresh and client_id:
        try:
            raw_refresh = encryption_util.decrypt_key(enc_refresh)
            async with httpx.AsyncClient(timeout=30) as client:
                data = await refresh_suno_token(
                    client,
                    refresh_token=raw_refresh,
                    client_id=client_id,
                )
                new_access = data.get("access_token")
                if new_access:
                    new_refresh = data.get("refresh_token") or raw_refresh
                    expires_in = data.get("expires_in")
                    new_expires_at = now + float(expires_in) if expires_in else None

                    if db is not None:
                        server = await get_server_settings_for_update(db)
                        audio_cfg = dict(server.audio_settings or {})
                        audio_cfg["suno_access_token_encrypted"] = encryption_util.encrypt_key(
                            new_access
                        )
                        audio_cfg["suno_refresh_token_encrypted"] = encryption_util.encrypt_key(
                            new_refresh
                        )
                        audio_cfg["suno_token_expires_at"] = new_expires_at
                        server.audio_settings = audio_cfg
                        await db.commit()

                    return str(new_access)
        except Exception as exc:
            logger.warning("Suno automatic token refresh failed: %s", exc)

    if enc_access:
        try:
            return encryption_util.decrypt_key(enc_access)
        except Exception:
            return None

    return None
