"""Connect and disconnect the server's Suno account (the admin's OAuth flow, free of HTTP)."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.audio_settings import normalize_audio_settings
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.engine.audio.suno_oauth import (
    DEFAULT_SUNO_MCP_URL,
    build_suno_authorize_url,
    cleared_token_fields,
    decode_suno_state,
    discover_suno_oauth,
    exchange_suno_code,
    register_suno_client,
    token_fields,
)


async def start_suno_connection(db: AsyncSession, callback_url: str) -> str:
    """Return the Suno sign-in URL; registers an OAuth client when none fits ``callback_url``."""
    current = normalize_audio_settings((await read_server_settings(db)).audio_settings)
    resource = str(current.get("suno_url") or DEFAULT_SUNO_MCP_URL)
    async with httpx.AsyncClient(timeout=15) as client:
        endpoints = await discover_suno_oauth(client, resource)
        client_id = current.get("suno_client_id")
        if not client_id or current.get("suno_redirect_uri") != callback_url:
            if not endpoints.registration_endpoint:
                raise ValueError("Suno offers no dynamic client registration.")
            client_id = await register_suno_client(
                client,
                callback_url,
                registration_endpoint=endpoints.registration_endpoint,
                scope=endpoints.scope,
            )
    url, _state = build_suno_authorize_url(
        callback_url, str(client_id), resource=resource, endpoints=endpoints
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
