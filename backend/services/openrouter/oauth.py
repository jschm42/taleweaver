"""Connect a server to OpenRouter without copying an API key (OAuth with PKCE).

https://openrouter.ai/docs/guides/overview/auth/oauth

The admin approves TaleWeaver on openrouter.ai, which returns a one-time code; the code and the
PKCE verifier are exchanged for an API key. The verifier is created here instead of in the
browser, because Web Crypto is missing on plain-HTTP pages (a server in the home network). It
travels to the browser and back inside an encrypted ``flow`` token, so no worker has to remember
anything between the two requests.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlencode, urlsplit

import httpx

from backend.core.security import encryption_util

logger = logging.getLogger(__name__)

AUTH_URL = "https://openrouter.ai/auth"
KEY_EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
KEY_INFO_URL = "https://openrouter.ai/api/v1/key"
KEY_LABEL = "TaleWeaver"
CALLBACK_PATH = "/openrouter/callback"
# Long enough to create an account and add credits on the way.
FLOW_TTL_SECONDS = 3600
_TIMEOUT = 20.0
_FLOW_PURPOSE = "openrouter-connect"


class OpenRouterConnectError(Exception):
    """The connection failed; the message is shown to the admin."""


@dataclass(frozen=True)
class ConnectRequest:
    auth_url: str
    flow: str


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _validated_callback(callback_url: str) -> str:
    """OpenRouter returns to HTTPS pages and to this computer (any port) only.

    The browser asks for a code instead when OpenRouter would refuse an HTTPS address, such as one
    in the home network (``frontend/src/utils/openRouterConnect.ts``).
    """
    parts = urlsplit(callback_url)
    is_local = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")
    if not (is_local or parts.scheme == "https") or not parts.hostname:
        raise OpenRouterConnectError("OpenRouter can only return to an HTTPS address or localhost.")
    if not parts.path.endswith(CALLBACK_PATH) or parts.query or parts.fragment or parts.username:
        raise OpenRouterConnectError("Invalid return address.")
    return callback_url


def start_connect(user_id: str, callback_url: Optional[str]) -> ConnectRequest:
    """Build the OpenRouter sign-in link; without a callback the page shows a code to copy."""
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(16) if callback_url else ""
    params = {
        "code_challenge": _challenge(verifier),
        "code_challenge_method": "S256",
        "key_label": KEY_LABEL,
    }
    if callback_url:
        params |= {"callback_url": _validated_callback(callback_url), "state": state}
    payload = {
        "purpose": _FLOW_PURPOSE,
        "verifier": verifier,
        "state": state,
        "user_id": user_id,
        "expires_at": time.time() + FLOW_TTL_SECONDS,
    }
    return ConnectRequest(
        auth_url=f"{AUTH_URL}?{urlencode(params)}",
        flow=encryption_util.encrypt_key(json.dumps(payload)),
    )


def _read_flow(flow: str, user_id: str, state: Optional[str]) -> str:
    """The PKCE verifier of ``flow`` if it belongs to this admin and this round trip."""
    try:
        payload = json.loads(encryption_util.decrypt_key(flow))
    except ValueError as exc:
        raise OpenRouterConnectError("This sign-in is not valid. Please start again.") from exc
    if not isinstance(payload, dict) or payload.get("purpose") != _FLOW_PURPOSE:
        raise OpenRouterConnectError("This sign-in is not valid. Please start again.")
    if payload["user_id"] != user_id:
        raise OpenRouterConnectError("This sign-in was started by another user.")
    if payload["expires_at"] < time.time():
        raise OpenRouterConnectError("This sign-in took too long. Please start again.")
    if not secrets.compare_digest(str(payload["state"]), state or ""):
        raise OpenRouterConnectError("This answer does not belong to your sign-in. Start again.")
    return str(payload["verifier"])


async def _request(
    method: str, url: str, client: Optional[httpx.AsyncClient], **kwargs
) -> httpx.Response:
    try:
        if client is not None:
            return await client.request(method, url, **kwargs)
        async with httpx.AsyncClient(timeout=_TIMEOUT) as own_client:
            return await own_client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        logger.warning("[OpenRouter] %s failed: %s", urlsplit(url).path, type(exc).__name__)
        raise OpenRouterConnectError(
            "OpenRouter could not be reached. Check the server's internet connection."
        ) from exc


async def exchange_code(
    flow: str,
    code: str,
    state: Optional[str],
    user_id: str,
    client: Optional[httpx.AsyncClient] = None,
) -> str:
    """Exchange the one-time code for an API key."""
    verifier = _read_flow(flow, user_id, state)
    response = await _request(
        "POST",
        KEY_EXCHANGE_URL,
        client,
        json={
            "code": code.strip(),
            "code_verifier": verifier,
            "code_challenge_method": "S256",
        },
    )
    if response.status_code in (400, 403):
        raise OpenRouterConnectError(
            "OpenRouter did not accept the code. It works once and for 10 minutes; start again."
        )
    if response.status_code >= 400:
        logger.warning("[OpenRouter] Key exchange answered HTTP %s", response.status_code)
        raise OpenRouterConnectError("OpenRouter did not return a key. Please try again later.")
    key = _json_object(response).get("key")
    if not isinstance(key, str) or not key:
        raise OpenRouterConnectError("OpenRouter did not return a key. Please try again later.")
    return key


def _json_object(response: httpx.Response) -> dict:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


async def needs_credits(api_key: str, client: Optional[httpx.AsyncClient] = None) -> Optional[bool]:
    """Whether the account never bought credits; ``None`` when OpenRouter does not say."""
    try:
        response = await _request(
            "GET", KEY_INFO_URL, client, headers={"Authorization": f"Bearer {api_key}"}
        )
    except OpenRouterConnectError:
        return None
    if response.status_code != 200:
        return None
    data = _json_object(response).get("data")
    free_tier = data.get("is_free_tier") if isinstance(data, dict) else None
    return free_tier if isinstance(free_tier, bool) else None
