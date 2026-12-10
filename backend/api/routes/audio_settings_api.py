"""Admin settings for audio generation (experimental ComfyUI workflow upload) and a test run."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Literal, Optional

import httpx
import jwt
from fastapi import APIRouter, Depends, File, HTTPException, Path, Query, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.audio_settings import (
    MAX_WORKFLOW_BYTES,
    SUNO_OAUTH_FIELDS,
    AudioSettings,
    audio_api_key,
    normalize_audio_settings,
    public_audio_settings,
    validate_audio_workflow,
)
from backend.core.auth import get_current_admin
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update, read_server_settings
from backend.engine.audio.audio_test_runs import audio_test_status, start_test_run
from backend.engine.audio.suno_connection import (
    disconnect_suno,
    finish_suno_connection,
    start_suno_connection,
)
from backend.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/settings/audio", tags=["Settings"])


class AudioSettingsPayload(BaseModel):
    """Everything except the workflow, which has its own upload endpoint."""

    enabled: bool = False
    comfyui_url: str = "http://127.0.0.1:8188"
    comfyui_timeout: int = Field(default=900, ge=1, le=3600)
    comfyui_output_node_id: str = Field(default="", max_length=64)
    default_duration: int = Field(default=30, ge=5, le=300)
    max_duration: int = Field(default=120, ge=5, le=600)
    max_generations_per_session: int = Field(default=20, ge=0, le=500)
    provider: Literal["comfyui", "lyria", "suno", "elevenlabs"] = "comfyui"
    lyria_clip_model: str = Field(default="lyria-3-clip-preview", min_length=1, max_length=100)
    lyria_full_model: str = Field(default="lyria-3.5", min_length=1, max_length=100)
    lyria_timeout: int = Field(default=300, ge=10, le=1800)
    lyria_wav: bool = False
    suno_url: str = "https://api.suno.com/mcp"
    suno_timeout: int = Field(default=300, ge=10, le=1800)
    suno_model: str = Field(default="", max_length=100)
    suno_spend_download_credits: bool = False
    elevenlabs_model: str = Field(default="music_v1", min_length=1, max_length=100)
    elevenlabs_timeout: int = Field(default=300, ge=10, le=1800)
    elevenlabs_force_instrumental: bool = True
    elevenlabs_output_format: str = Field(default="mp3_44100_128", pattern=r"^mp3_\d{5}_\d{3}$")


class AudioTestPayload(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=1000)
    duration: Optional[int] = Field(default=None, ge=5, le=600)


async def _store(db: AsyncSession, values: dict[str, Any]) -> dict[str, Any]:
    server = await get_server_settings_for_update(db)
    current = normalize_audio_settings(server.audio_settings)
    for field in SUNO_OAUTH_FIELDS:
        if field not in values and field in current:
            values[field] = current[field]
    merged = {**current, **values}
    try:
        server.audio_settings = AudioSettings.model_validate(merged).model_dump()
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc.errors()[0]["msg"])) from exc
    await db.commit()
    return public_audio_settings(server.audio_settings)


@router.get("")
async def get_audio_settings(
    db: AsyncSession = Depends(get_db), _admin: User = Depends(get_current_admin)
) -> dict[str, Any]:
    return public_audio_settings((await read_server_settings(db)).audio_settings)


@router.post("")
async def update_audio_settings(
    payload: AudioSettingsPayload,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    return await _store(db, payload.model_dump())


@router.post("/workflow")
async def upload_audio_workflow(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    """Store an API-format ComfyUI workflow (JSON file) with a {{prompt}} placeholder."""
    raw = await file.read(MAX_WORKFLOW_BYTES + 1)
    if len(raw) > MAX_WORKFLOW_BYTES:
        raise HTTPException(status_code=400, detail="The workflow is larger than 512 KiB.")
    try:
        workflow = json.loads(raw.decode("utf-8"))
        validate_audio_workflow(workflow)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="The file is not valid JSON.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    name = os.path.basename(file.filename or "workflow.json")[:200]
    return await _store(db, {"comfyui_workflow": workflow, "comfyui_workflow_name": name})


@router.delete("/workflow")
async def delete_audio_workflow(
    db: AsyncSession = Depends(get_db), _admin: User = Depends(get_current_admin)
) -> dict[str, Any]:
    return await _store(db, {"comfyui_workflow": None, "comfyui_workflow_name": ""})


@router.post("/test")
async def start_audio_test(
    payload: AudioTestPayload,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    """Start rendering one clip with the stored workflow; poll ``GET /test/{id}`` for the result.

    The render runs in the background because it can take minutes (model loading on the first
    run), much longer than a browser request may stay open.
    """
    settings = normalize_audio_settings((await read_server_settings(db)).audio_settings)
    track = {"prompt": payload.prompt, "duration": payload.duration}
    try:
        return start_test_run(track, settings, audio_api_key(admin, settings))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/test/{run_id}")
async def get_audio_test(
    run_id: str = Path(..., pattern=r"^[a-f0-9]{16}$"),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    """Status of a test run: running, done (url, bytes) or failed (error); plus elapsed seconds."""
    status = audio_test_status(run_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Test run not found (the server restarted?).")
    return status


SUNO_ADMIN_URL = "/admin?section=audio"
# Suno's OAuth ``error`` codes shown as they are; anything else becomes "authorization_failed",
# so no value from the request ever ends up in the redirect URL.
SUNO_OAUTH_ERRORS = {"access_denied", "invalid_scope", "server_error", "temporarily_unavailable"}


def _back_to_admin(query: str) -> RedirectResponse:
    return RedirectResponse(url=f"{SUNO_ADMIN_URL}&{query}", status_code=302)


def _known_error(error: str) -> str:
    return next((code for code in SUNO_OAUTH_ERRORS if code == error), "authorization_failed")


@router.get("/suno/oauth/start")
async def start_suno_oauth(
    origin: str = Query(..., max_length=200, description="The admin page's window.location.origin"),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, str]:
    """Return the Suno sign-in URL (registers an OAuth client with Suno when needed).

    Suno redirects the admin's browser back to ``<origin>/callback`` (a frontend route), so the
    browser's own origin decides the redirect URI, not the backend's address behind a proxy.
    """
    try:
        return {"url": await start_suno_connection(db, origin)}
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"Suno OAuth setup failed: {exc}") from exc


@router.get("/suno/oauth/callback")
async def suno_oauth_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    """Suno's redirect after sign-in: no admin cookie here, the signed state carries the flow."""
    if error:
        return _back_to_admin(f"suno_error={_known_error(error)}")
    if not code or not state:
        return _back_to_admin("suno_error=missing_credentials")
    try:
        await finish_suno_connection(db, code, state)
    except jwt.PyJWTError:
        return _back_to_admin("suno_error=invalid_state")
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("Suno OAuth callback failed: %s", exc)
        return _back_to_admin("suno_error=token_exchange_failed")
    return _back_to_admin("suno=connected")


@router.post("/suno/oauth/disconnect")
async def disconnect_suno_oauth(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
) -> dict[str, Any]:
    """Disconnect the Suno account by clearing the stored OAuth tokens."""
    return public_audio_settings(await disconnect_suno(db))
