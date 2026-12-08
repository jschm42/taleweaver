"""Live model lists per provider for the admin settings and the setup wizard."""

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from backend.core.api_keys import PersonalKeyRequiredError, resolve_api_key
from backend.core.auth import get_current_admin
from backend.models.user import User
from backend.services.model_discovery import (
    discover_models,
    supports_custom_base,
    supports_kind,
)
from backend.utils.path_security import validate_provider_url

router = APIRouter(prefix="/settings/models", tags=["Model Discovery"])
logger = logging.getLogger(__name__)


class ModelInfo(BaseModel):
    id: str
    label: str


class ModelListResponse(BaseModel):
    provider: str
    kind: Literal["llm", "image"]
    source: Literal["live", "static", "fallback"]
    error: Optional[str] = None
    models: list[ModelInfo]


def _resolve_api_key(user: User, provider: str) -> Optional[str]:
    """Environment first (as at runtime), then the stored server key.

    ``get_current_user`` lays the server settings over ``user``, so its keys are current.
    """
    try:
        return resolve_api_key(user.encrypted_api_keys, provider)
    except PersonalKeyRequiredError:
        return None


def _validated_base_url(provider: str, base_url: Optional[str]) -> Optional[str]:
    """Custom endpoints are honoured for self-hosted providers only, and SSRF-checked."""
    if not base_url or not supports_custom_base(provider):
        return None
    if provider == "custom_openai":
        from backend.core.custom_openai import validate_custom_url

        return validate_custom_url(base_url)
    try:
        return validate_provider_url(base_url)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.get("", response_model=ModelListResponse)
async def list_provider_models(
    provider: str,
    kind: Literal["llm", "image"] = "llm",
    base_url: Optional[str] = None,
    refresh: bool = False,
    current_user: User = Depends(get_current_admin),
):
    """List a provider's models for a role, live when possible.

    `base_url` only applies to Ollama, Stable Diffusion and ComfyUI and is ignored
    otherwise; Lumigen always uses the saved `lumigen_url` so the stored Bearer token
    is never sent to a query-supplied host. `refresh` bypasses the 10-minute cache.
    """
    provider_id = provider.lower()
    if not supports_kind(provider_id, kind):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Provider '{provider}' does not offer {kind} models."
        )
    target_base = base_url
    if provider_id == "custom_openai" and not target_base:
        target_base = (current_user.llm_settings or {}).get("custom_openai_url") or None
    elif provider_id == "lumigen":
        target_base = (current_user.t2i_settings or {}).get("lumigen_url") or None
    result = await discover_models(
        provider_id,
        kind,
        api_key=_resolve_api_key(current_user, provider_id),
        base_url=_validated_base_url(provider_id, target_base),
        refresh=refresh,
    )
    return ModelListResponse(
        provider=provider_id,
        kind=kind,
        source=result.source,
        error=result.error,
        models=[ModelInfo(id=m.id, label=m.label) for m in result.models],
    )


class LumigenOptionItem(BaseModel):
    id: int | str
    name: str
    model: Optional[str] = None
    aspect_ratio: Optional[str] = None


class LumigenOptionsResponse(BaseModel):
    profiles: list[LumigenOptionItem] = []
    categories: list[LumigenOptionItem] = []
    error: Optional[str] = None


@router.get("/lumigen-options", response_model=LumigenOptionsResponse)
async def list_lumigen_options(
    current_user: User = Depends(get_current_admin),
):
    """Fetch Lumigen MCP profiles and categories from the saved Lumigen URL."""
    from backend.engine.media.lumigen import DEFAULT_LUMIGEN_URL, discover_options

    api_key = _resolve_api_key(current_user, "lumigen")
    if not api_key:
        return LumigenOptionsResponse(error="No API key configured for Lumigen MCP.")
    saved_url = (current_user.t2i_settings or {}).get("lumigen_url")
    target_url = _validated_base_url("lumigen", saved_url) or DEFAULT_LUMIGEN_URL
    try:
        data = await discover_options(target_url, api_key)
    except Exception as exc:
        return LumigenOptionsResponse(error=str(exc))
    return LumigenOptionsResponse(
        profiles=[
            LumigenOptionItem(
                id=p["id"],
                name=str(p["name"]),
                model=p.get("model"),
                aspect_ratio=p.get("aspect_ratio"),
            )
            for p in data["profiles"]
            if isinstance(p, dict) and p.get("name")
        ],
        categories=[
            LumigenOptionItem(id=c["id"], name=str(c["name"]))
            for c in data["categories"]
            if isinstance(c, dict) and c.get("name")
        ],
    )
