"""Connect the server to OpenRouter and apply a suggested set of models (admin only)."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.settings_normalization import (
    normalize_llm_settings,
    normalize_t2i_settings,
)
from backend.core.api_keys import PersonalKeyRequiredError, resolve_api_key
from backend.core.auth import get_current_admin
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.global_settings import get_server_settings_for_update
from backend.core.security import encryption_util
from backend.models.user import User
from backend.services.model_discovery import clear_cache as clear_model_discovery_cache
from backend.services.openrouter import model_sets, oauth

router = APIRouter(prefix="/settings/openrouter", tags=["OpenRouter"])

PROVIDER = "openrouter"


class ConnectStartPayload(BaseModel):
    # Omitted when OpenRouter cannot return to this address (plain HTTP in the home network).
    callback_url: Optional[str] = Field(default=None, max_length=500)


class ConnectStartResponse(BaseModel):
    auth_url: str
    flow: str


class ConnectCompletePayload(BaseModel):
    flow: str = Field(max_length=4000)
    code: str = Field(min_length=1, max_length=500)
    state: Optional[str] = Field(default=None, max_length=200)


class ConnectionResponse(BaseModel):
    connected: bool
    # True: the account never bought credits. None: unknown.
    needs_credits: Optional[bool] = None


class SuggestedModel(BaseModel):
    role: Literal["fast", "story", "builder", "image_quick", "image_detailed"]
    id: str
    name: str


class ModelSetResponse(BaseModel):
    id: model_sets.SetId
    title: str
    description: str
    recommended: bool
    cost_per_100_turns: Optional[float] = None
    models: list[SuggestedModel]


class ApplyPayload(BaseModel):
    set_id: model_sets.SetId
    include_images: bool = True


def _reject_environment_key() -> None:
    if settings.get_env_api_key(PROVIDER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The OpenRouter key is managed via environment variables and cannot be changed here.",
        )


@router.post("/connect/start", response_model=ConnectStartResponse)
async def start_connect(
    payload: ConnectStartPayload, current_user: User = Depends(get_current_admin)
):
    """Return the OpenRouter sign-in link and the token that completes the sign-in."""
    _reject_environment_key()
    try:
        request = oauth.start_connect(str(current_user.id), payload.callback_url)
    except oauth.OpenRouterConnectError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return ConnectStartResponse(auth_url=request.auth_url, flow=request.flow)


@router.post("/connect/complete", response_model=ConnectionResponse)
async def complete_connect(
    payload: ConnectCompletePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Exchange the one-time code for an API key and store it encrypted as the server key."""
    _reject_environment_key()
    user_id = str(current_user.id)
    # End the read transaction: the exchange waits for OpenRouter.
    await db.commit()
    try:
        api_key = await oauth.exchange_code(payload.flow, payload.code, payload.state, user_id)
    except oauth.OpenRouterConnectError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    server = await get_server_settings_for_update(db)
    server.encrypted_api_keys = {
        **(server.encrypted_api_keys or {}),
        PROVIDER: encryption_util.encrypt_key(api_key),
    }
    await db.commit()
    clear_model_discovery_cache()
    return ConnectionResponse(connected=True, needs_credits=await oauth.needs_credits(api_key))


@router.get("/status", response_model=ConnectionResponse)
async def connection_status(current_user: User = Depends(get_current_admin)):
    """Whether a usable OpenRouter key exists and whether its account still needs credits."""
    try:
        api_key = resolve_api_key(current_user.encrypted_api_keys, PROVIDER)
    except PersonalKeyRequiredError:
        api_key = None
    if not api_key:
        return ConnectionResponse(connected=False)
    return ConnectionResponse(connected=True, needs_credits=await oauth.needs_credits(api_key))


@router.get("/model-sets", response_model=list[ModelSetResponse])
async def list_model_sets(_user: User = Depends(get_current_admin)):
    """The suggested model sets with the models OpenRouter offers today."""
    return [
        ModelSetResponse(
            id=entry.spec.id,
            title=entry.spec.title,
            description=entry.spec.description,
            recommended=entry.spec.id == model_sets.RECOMMENDED_SET,
            cost_per_100_turns=entry.estimate,
            models=[
                SuggestedModel(role=role, id=model.id, name=model.name)
                for role, model in entry.models.items()
            ],
        )
        for entry in await model_sets.resolve_model_sets()
    ]


@router.post("/model-sets/apply")
async def apply_model_set(
    payload: ApplyPayload,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_admin),
):
    """Use a set for all text passes and, if wanted, for images. Other settings are kept."""
    await db.commit()
    resolved = await model_sets.resolve_model_sets()
    chosen = next(entry for entry in resolved if entry.spec.id == payload.set_id)
    server = await get_server_settings_for_update(db)
    server.llm_settings = normalize_llm_settings(
        {**normalize_llm_settings(server.llm_settings), **model_sets.llm_changes(chosen)}
    )
    if payload.include_images:
        server.t2i_settings = normalize_t2i_settings(
            {**normalize_t2i_settings(server.t2i_settings), **model_sets.image_changes(chosen)}
        )
    await db.commit()
    return {"status": "success", "message": f"{chosen.spec.title} models are now in use."}
