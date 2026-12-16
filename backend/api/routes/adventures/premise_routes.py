"""``POST /{template_id}/generate-premise``: drafts the GM premise from the plot.

Like ``generate-field`` it stores nothing; the editor shows the draft and saves it with the
regular template PATCH. The source is the plot and the chapter titles, never the story text
(docs/specs/gm_context.md). Logic: ``engine/adventures/premise.py``.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.schemas import (
    PremiseGenerationRequest,
    PremiseGenerationResponse,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.adventures import premise
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Adventures"])


@router.post("/{template_id}/generate-premise", response_model=PremiseGenerationResponse)
async def generate_premise(
    template_id: str,
    payload: PremiseGenerationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PremiseGenerationResponse:
    """Drafts a premise from the (unsaved or stored) plot with the small model; stores nothing."""
    result = await db.execute(
        select(AdventureTemplate).where(
            (AdventureTemplate.id == template_id) & (AdventureTemplate.owner_id == current_user.id)
        )
    )
    adv = result.scalars().first()
    if not adv:
        raise HTTPException(status_code=404, detail="AdventureTemplate not found.")

    plot = (payload.plot if payload.plot is not None else adv.plot) or ""
    if not plot.strip():
        raise HTTPException(status_code=400, detail="Plot is empty.")

    try:
        draft = await premise.generate_premise(
            current_user,
            title=payload.title or adv.title,
            plot=plot,
            sequences=adv.sequences,
            language=payload.language or adv.language,
        )
    except Exception as exc:
        logger.error("Failed to generate the premise for %s: %s", template_id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the premise.") from exc
    if not draft:
        raise HTTPException(status_code=500, detail="Failed to generate the premise.")
    return PremiseGenerationResponse(generated_text=draft)
