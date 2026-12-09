"""Connect and disconnect the server's Suno account (the admin's OAuth flow, free of HTTP)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.audio_settings import normalize_audio_settings
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.engine.audio.suno_oauth import (
    DEFAULT_SUNO_MCP_URL,
    SunoOAuthEndpoints,
    build_suno_authorize_url,
    cleared_token_fields,
    decode_suno_state,
    discover_suno_oauth,
    exchange_suno_code,
    register_suno_client,
    token_fields,
)

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
CALLBACK_PATH = "/callback"


def redirect_candidates(browser_origin: str) -> list[str]:
    """Redirect URIs to offer Suno, most likely accepted first.

    Hosted MCP authorization servers usually accept only ``https`` URIs and loopback
    ``http://localhost:<port>/callback`` (what desktop MCP clients register). ``/callback`` is a
    frontend route that forwards the code to the API callback.
    """
    parsed = urlparse(browser_origin)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Invalid browser origin.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if parsed.hostname not in LOOPBACK_HOSTS:
        if parsed.scheme != "https":
            raise ValueError(
                "Suno accepts only https or localhost redirects. Open TaleWeaver via "
                "http://localhost:<port> or serve it over https to connect the Suno account."
            )
        return [f"https://{parsed.netloc}{CALLBACK_PATH}"]
    # The browser's own host first: its login (local storage) belongs to that origin.
    own = f"http://{parsed.netloc}{CALLBACK_PATH}"
    others = [f"http://{host}:{port}{CALLBACK_PATH}" for host in ("localhost", "127.0.0.1")]
    return [own, *(uri for uri in others if uri != own)]


async def _client_for(
    client: httpx.AsyncClient,
    current: dict[str, Any],
    candidates: list[str],
    endpoints: SunoOAuthEndpoints,
) -> tuple[str, str]:
    """Reuse the registered client when its redirect URI fits, else register a new one."""
    stored_id, stored_uri = current.get("suno_client_id"), current.get("suno_redirect_uri")
    if stored_id and stored_uri in candidates:
        return str(stored_id), str(stored_uri)
    if not endpoints.registration_endpoint:
        raise ValueError("Suno offers no dynamic client registration.")
    errors: list[str] = []
    for redirect_uri in candidates:
        try:
            client_id = await register_suno_client(
                client,
                redirect_uri,
                registration_endpoint=endpoints.registration_endpoint,
                scope=endpoints.scope,
            )
        except ValueError as exc:
            errors.append(f"{redirect_uri}: {exc}")
            continue
        return client_id, redirect_uri
    raise ValueError("Suno refused every redirect URI. " + " | ".join(errors))


async def start_suno_connection(db: AsyncSession, browser_origin: str) -> str:
    """Return the Suno sign-in URL; registers an OAuth client when none fits this browser."""
    candidates = redirect_candidates(browser_origin)
    current = normalize_audio_settings((await read_server_settings(db)).audio_settings)
    resource = str(current.get("suno_url") or DEFAULT_SUNO_MCP_URL)
    async with httpx.AsyncClient(timeout=15) as client:
        endpoints = await discover_suno_oauth(client, resource)
        client_id, redirect_uri = await _client_for(client, current, candidates, endpoints)
    url, _state = build_suno_authorize_url(
        redirect_uri, client_id, resource=resource, endpoints=endpoints
    )
    return url


async def finish_suno_connection(db: AsyncSession, code: str, state: str) -> None:
    """Exchange the authorization code and store client and tokens (encrypted)."""
    state_data = decode_suno_state(state)
    async with httpx.AsyncClient(timeout=30) as client:
        tokens = await exchange_suno_code(
            client,
            code=code,
            verifier=state_data["verifier"],
            redirect_uri=state_data["redirect_uri"],
            client_id=state_data["client_id"],
            resource=state_data["resource"],
            token_endpoint=state_data["token_endpoint"],
        )
    server = await get_server_settings_for_update(db)
    current = normalize_audio_settings(server.audio_settings)
    current.update(
        {
            "suno_client_id": state_data["client_id"],
            "suno_redirect_uri": state_data["redirect_uri"],
            "suno_token_endpoint": state_data["token_endpoint"],
            **token_fields(tokens),
        }
    )
    server.audio_settings = current
    await db.commit()


async def disconnect_suno(db: AsyncSession) -> dict[str, Any]:
    """Forget the Suno tokens (the registered client is kept for the next sign-in)."""
    server = await get_server_settings_for_update(db)
    current = normalize_audio_settings(server.audio_settings)
    current.update(cleared_token_fields())
    server.audio_settings = current
    await db.commit()
    return current
