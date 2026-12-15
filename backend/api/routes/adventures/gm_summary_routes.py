"""``POST /{template_id}/generate-gm-summary``: drafts a GM summary of the story text.

Like ``generate-field`` it stores nothing; the editor shows the draft and saves it with the
regular template PATCH. Logic: ``engine/adventures/gm_summary.py``.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.schemas import (
    GMSummaryGenerationRequest,
    GMSummaryGenerationResponse,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.adventures import gm_summary
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Adventures"])


@router.post("/{template_id}/generate-gm-summary", response_model=GMSummaryGenerationResponse)
async def generate_gm_summary(
    template_id: str,
    payload: GMSummaryGenerationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GMSummaryGenerationResponse:
    """Condenses the (unsaved or stored) story text with the small model; nothing is stored."""
    result = await db.execute(
        select(AdventureTemplate).where(
            (AdventureTemplate.id == template_id) & (AdventureTemplate.owner_id == current_user.id)
        )
    )
    adv = result.scalars().first()
    if not adv:
        raise HTTPException(status_code=404, detail="AdventureTemplate not found.")

    source = payload.original_prompt if payload.original_prompt is not None else adv.original_prompt
    source = (source or "").strip()
    if not source:
        raise HTTPException(status_code=400, detail="Story text is empty.")

    try:
        summary = await gm_summary.generate_gm_summary(
            current_user,
            title=payload.title or adv.title,
            original_prompt=source,
            language=payload.language or adv.language,
        )
    except Exception as exc:
        logger.error("Failed to generate the GM summary for %s: %s", template_id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate the GM summary.") from exc
    if not summary:
        raise HTTPException(status_code=500, detail="Failed to generate the GM summary.")
    return GMSummaryGenerationResponse(generated_text=summary)
