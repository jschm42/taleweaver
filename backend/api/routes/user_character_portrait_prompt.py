"""AI help for a library character's portrait prompt (the "Draw a portrait" dialog).

With an empty field the small model writes an image prompt from the stored sheet (name, role,
description, appearance keywords); with text in the field it improves that prompt. Same
prompts as the editor's visual suggest / enhance. Nothing is stored.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.prompt_enhancer import enhance_image_prompt
from backend.api.routes.adventures.templates import _small_model_choice
from backend.api.routes.user_character_access import owned_character
from backend.core import prompts
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.llm_router import GameMasterLLM
from backend.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_IMAGE_PROMPT = 1500


class PortraitPromptRequest(BaseModel):
    prompt: str = Field("", max_length=MAX_IMAGE_PROMPT)


class PortraitPromptResponse(BaseModel):
    prompt: str


def _sheet_description(sheet: dict) -> str:
    lines = [
        f"Role: {sheet.get('role')}" if sheet.get("role") else "",
        str(sheet.get("description") or "").strip(),
        f"Visual appearance keywords: {sheet.get('appearance')}" if sheet.get("appearance") else "",
    ]
    return "\n".join(line for line in lines if line)


async def _suggest_from_sheet(user: User, sheet: dict) -> str:
    provider, model = _small_model_choice(user)
    llm = GameMasterLLM(user=user, provider=provider, model_category="small")
    return await llm.aexecute_simple_task(
        system_prompt=prompts.IMAGE_PROMPT_SUGGESTION_SYSTEM_PROMPT,
        user_prompt=prompts.IMAGE_PROMPT_SUGGESTION_USER_PROMPT_TEMPLATE.format(
            target_type="PROTAGONIST",
            name=sheet.get("name") or "Hero",
            description=_sheet_description(sheet) or "A hero ready for adventure.",
        ),
        model=model,
    )


async def _prompt_text(user: User, sheet: dict, current: str) -> str:
    if not current:
        return await _suggest_from_sheet(user, sheet)
    return await enhance_image_prompt(
        current_user=user,
        prompt=current,
        target_type="protagonist",
        appearance=sheet.get("appearance") or None,
    )


@router.post("/{character_id}/portrait/suggest-prompt", response_model=PortraitPromptResponse)
async def suggest_portrait_prompt(
    character_id: str,
    payload: PortraitPromptRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortraitPromptResponse:
    """An image prompt from the sheet, or the given prompt improved."""
    character = await owned_character(db, character_id, current_user)
    try:
        text = await _prompt_text(current_user, character.sheet or {}, payload.prompt.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="No language model is set up for AI generation."
        ) from exc
    except Exception as exc:
        logger.error("Portrait prompt failed for character %s: %s", character_id, exc)
        raise HTTPException(status_code=500, detail="Failed to write the portrait prompt.") from exc
    return PortraitPromptResponse(prompt=text.strip().strip('"').strip()[:MAX_IMAGE_PROMPT])
