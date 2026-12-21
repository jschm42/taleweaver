"""Artwork generator of the single-card designer.

The player sees an image before it belongs to the card, so every image is a draft first
(``data/decks/<user_id>/drafts/``):

* ``POST /cards/art/suggest-prompt`` writes an image prompt from the unsaved card, or improves
  the given one, with the small model. Nothing is stored.
* ``POST /cards/art/draft`` draws a 2:3 draft from the unsaved card. Returns ``{image_url}``.
* ``POST /cards/art/discard`` deletes drafts nobody kept (deck cover drafts too).

Saving the card with ``art_draft_url`` (``cards_designer_api.py``) keeps a draft.
"""

from __future__ import annotations

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.routes.adventures.prompt_enhancer import enhance_image_prompt
from backend.api.routes.cards_designer_api import small_llm
from backend.api.routes.deck_art_api import COLLECTION_JOB_KEY, draw_art, ensure_t2i_ready
from backend.core import prompts
from backend.core.auth import get_current_user
from backend.core.style_catalog import resolve_style_instruction
from backend.engine.cards.art import MAX_PROMPT_CHARS, card_art_draft_dir, card_art_prompt
from backend.engine.cards.card_content import CardContentError, normalize_keywords
from backend.engine.cards.card_generator import card_art_description
from backend.engine.cards.models import CardDefinition, CardKind
from backend.models.user import User
from backend.utils.image_drafts import discard_image_draft, prune_image_drafts

logger = logging.getLogger(__name__)

router = APIRouter()

URL_MAX = 500
MAX_DISCARD = 50


class CardArtSubject(BaseModel):
    """The parts of the unsaved card the artwork is based on."""

    name: str = Field(default="", max_length=80)
    kind: CardKind = CardKind.FIGHTER
    keywords: list[str] = Field(default_factory=list, max_length=8)
    flavor: str = Field(default="", max_length=400)
    image_prompt: str = Field(default="", max_length=MAX_PROMPT_CHARS)


class CardArtDraftPayload(CardArtSubject):
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"


class CardArtDiscardPayload(BaseModel):
    image_urls: list[str] = Field(max_length=MAX_DISCARD)


def _subject_card(payload: CardArtSubject) -> CardDefinition:
    name = payload.name.strip()
    if not name and not payload.image_prompt.strip():
        raise HTTPException(status_code=400, detail="Enter a card name or an image prompt first.")
    try:
        keywords = normalize_keywords(payload.keywords)
    except CardContentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CardDefinition(
        id="DRAFT",
        name=name or "Untitled card",
        kind=payload.kind,
        cost=0,
        keywords=keywords,
        flavor=payload.flavor.strip(),
        image_prompt=payload.image_prompt.strip() or None,
    )


async def write_art_prompt(
    user: User,
    *,
    prompt: str,
    name: str,
    description: str,
    target_type: str,
    format_note: str = "vertical 2:3 fantasy illustration",
) -> str:
    """Improves ``prompt``, or writes one from the description when it is empty (small model)."""
    try:
        if prompt:
            text = await enhance_image_prompt(user, prompt, target_type=target_type)
        else:
            llm, model = small_llm(user)
            text = await llm.aexecute_simple_task(
                system_prompt=prompts.IMAGE_PROMPT_SUGGESTION_SYSTEM_PROMPT,
                user_prompt=prompts.IMAGE_PROMPT_SUGGESTION_USER_PROMPT_TEMPLATE.format(
                    target_type=f"{target_type.upper()} ({format_note}, English prompt)",
                    name=name,
                    description=description,
                ),
                model=model,
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Image prompt for %s failed for user %s: %s", target_type, user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to write the image prompt.") from exc
    return text.strip().strip('"').strip()[:MAX_PROMPT_CHARS]


async def draw_art_draft(
    user: User,
    prompt: str,
    *,
    style: Optional[str],
    quality: Literal["simple", "advanced"],
    entity_type: Literal["COVER", "SCENE"] = "COVER",
) -> str:
    """Draws a draft (2:3 cover or 16:9 scene) into the user's drafts folder; returns its URL."""
    ensure_t2i_ready(user, quality)
    style_name = (style or "").strip()
    folder = card_art_draft_dir(user.id)
    prune_image_drafts(folder)
    try:
        url = await draw_art(
            user,
            COLLECTION_JOB_KEY,
            prompt,
            style_instruction=(
                resolve_style_instruction([style_name], user.image_styles_catalog)
                if style_name
                else None
            ),
            quality=quality,
            target_dir=folder,
            entity_type=entity_type,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Drawing the artwork timed out.") from exc
    except Exception as exc:
        logger.warning("Artwork draft failed for user %s: %s", user.id, exc)
        raise HTTPException(
            status_code=502, detail=str(exc) or "Failed to generate the artwork."
        ) from exc
    if not url:
        raise HTTPException(status_code=502, detail="Image provider returned no image.")
    return url


@router.post("/art/suggest-prompt")
async def suggest_card_art_prompt(
    payload: CardArtSubject,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    card = _subject_card(payload)
    prompt = await write_art_prompt(
        current_user,
        prompt=card.image_prompt or "",
        name=card.name,
        description=card_art_description(card),
        target_type="card artwork",
    )
    return {"prompt": prompt}


@router.post("/art/draft")
async def draw_card_art_draft(
    payload: CardArtDraftPayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    url = await draw_art_draft(
        current_user,
        card_art_prompt(_subject_card(payload)),
        style=payload.image_style,
        quality=payload.quality,
    )
    return {"image_url": url}


@router.post("/art/discard", status_code=204)
async def discard_card_art_drafts(
    payload: CardArtDiscardPayload,
    current_user: User = Depends(get_current_user),
) -> None:
    folder = card_art_draft_dir(current_user.id)
    for url in payload.image_urls:
        discard_image_draft(folder, url[:URL_MAX])
