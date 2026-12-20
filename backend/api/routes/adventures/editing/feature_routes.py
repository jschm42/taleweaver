"""Editor endpoint for the feature module switches (page "Features & token budget").

``POST /{template_id}/editor/features/estimate`` estimates the token budget of both passes for a
draft of the switches (measured on the user's latest session, nothing stored).
``GET /{template_id}/editor/features`` lists every module with its stored state, whether the
adventure has its content and whether it applies. Saving goes through the adventure update
(``PATCH /{template_id}`` with ``features``), like the other adventure settings.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.adventures.schemas import FeatureEstimateRequest
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.features.overview import feature_overview
from backend.engine.features.token_estimate import estimate_adventure_budget
from backend.models.user import User

router = APIRouter(tags=["Editor"])


@router.get("/{template_id}/editor/features")
async def get_feature_overview(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    adventure = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    return await feature_overview(db, adventure)


@router.post("/{template_id}/editor/features/estimate")
async def estimate_feature_tokens(
    template_id: str,
    payload: FeatureEstimateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Pass 1 / Pass 2 token estimate with the draft switches; nothing is stored."""
    adventure = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    return await estimate_adventure_budget(db, adventure, current_user, payload.features)
