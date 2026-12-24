"""Background job endpoints to generate 2:3 card artwork for a Talewyrd deck."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Literal, Optional

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import build_user_card_catalog, owned_deck
from backend.core.api_keys import resolve_api_key
from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.database import AsyncSessionLocal, get_db
from backend.core.global_settings import apply_global_settings
from backend.core.style_catalog import resolve_style_instruction
from backend.engine.cards.art import (
    CardArtItemResult,
    DeckArtJobRegistry,
    DeckArtJobState,
    card_art_prompt,
    deck_art_dir,
    remove_card_art,
)
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.models import CardDefinition
from backend.engine.cards.packages.provenance import CardState, card_status
from backend.engine.media.media_engine import MediaEngine
from backend.models.user import User
from backend.models.user_card import UserCard

logger = logging.getLogger(__name__)

router = APIRouter()

deck_art_jobs = DeckArtJobRegistry()
# Replaced in tests; background tasks cannot share the HTTP request's DB session.
session_factory = AsyncSessionLocal
_background_tasks: set[asyncio.Task[None]] = set()
_KEYLESS_PROVIDERS = {"ollama", "stable_diffusion", "comfyui"}
COLLECTION_JOB_KEY = "collection"


class GenerateDeckImagesPayload(BaseModel):
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"
    overwrite_existing: bool = False


def ensure_t2i_ready(user: User, quality: Literal["simple", "advanced"]) -> None:
    t2i = user.t2i_settings or {}
    prefix = "advanced" if quality == "advanced" else "simple"
    provider = str(t2i.get(f"{prefix}_model_provider") or t2i.get("provider") or "openai").lower()
    model = t2i.get(f"{prefix}_model")
    if not model:
        raise HTTPException(
            status_code=400,
            detail=f"No {prefix} image model is configured in Admin console → Visuals.",
        )
    if provider not in _KEYLESS_PROVIDERS and not resolve_api_key(
        user.encrypted_api_keys, provider
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Missing API key for image provider '{provider}'. Check Admin console → API keys.",
        )


def _keeps_shipped_art(row: UserCard, card: CardDefinition) -> bool:
    """An installed original that came with artwork keeps it; core and own art stays redrawable."""
    if card.origin == "base":
        return False
    status = card_status(row, card)
    return status.state is CardState.ORIGINAL and not status.art_editable


def _unique_deck_card_ids(cards: list[dict[str, Any]] | None) -> list[str]:
    seen: list[str] = []
    for entry in cards or []:
        cid = str(entry.get("card_id") or "").strip()
        if cid and cid not in seen:
            seen.append(cid)
    return seen


async def _persist_card_art(
    db: AsyncSession,
    user: User,
    card: CardDefinition,
    url: str,
    style: Optional[str],
) -> None:
    res = await db.execute(
        select(UserCard).where(UserCard.user_id == user.id, UserCard.card_id == card.id)
    )
    row = res.scalars().first()
    old_url = row.image_url if row else None
    if row is None:
        origin = "base" if card.id in BASE_SET_CARDS else card.origin
        definition = {} if origin == "base" else card.model_dump(exclude={"image_url"})
        row = UserCard(
            id=str(uuid6.uuid7()),
            user_id=user.id,
            card_id=card.id,
            set_label=card.set_id,
            definition=definition,
            origin=origin,
            image_style=style,
            image_url=url,
        )
        db.add(row)
    else:
        row.image_style = style
        row.image_url = url
    await db.commit()
    if old_url and old_url != url:
        remove_card_art(user.id, old_url)


async def draw_art(
    user: User,
    scope_id: str,
    prompt: str,
    *,
    style_instruction: Optional[str],
    quality: Literal["simple", "advanced"],
    target_dir: str,
    entity_type: Literal["COVER", "SCENE"] = "COVER",
) -> Optional[str]:
    """Draw one image (2:3 cover or 16:9 scene) into ``target_dir``; returns its URL, stores nothing."""
    return await asyncio.wait_for(
        MediaEngine.generate_entity_image(
            prompt=prompt,
            adventure_id=scope_id,
            entity_id=uuid.uuid4().hex,
            entity_type=entity_type,
            user_config={"t2i_settings": user.t2i_settings},
            api_keys=user.encrypted_api_keys,
            style_instruction=style_instruction,
            use_advanced_model=(quality == "advanced"),
            target_dir=target_dir,
        ),
        timeout=float(settings.VISUAL_TIMEOUT),
    )


async def _generate_one_card(
    db: AsyncSession,
    user: User,
    deck_id: str,
    card: CardDefinition,
    *,
    style: Optional[str],
    style_instruction: Optional[str],
    quality: Literal["simple", "advanced"],
    target_dir: str,
) -> CardArtItemResult:
    try:
        url = await draw_art(
            user,
            deck_id,
            card_art_prompt(card),
            style_instruction=style_instruction,
            quality=quality,
            target_dir=target_dir,
        )
    except Exception as exc:
        logger.warning("Card art generation failed for '%s': %s", card.id, exc)
        return CardArtItemResult(
            card_id=card.id,
            card_name=card.name,
            status="failed",
            error=str(exc),
        )
    if not url:
        return CardArtItemResult(
            card_id=card.id,
            card_name=card.name,
            status="failed",
            error="Image provider returned no image.",
        )
    await _persist_card_art(db, user, card, url, style)
    return CardArtItemResult(
        card_id=card.id,
        card_name=card.name,
        status="generated",
        image_url=url,
    )


async def _run_job_body(
    job: DeckArtJobState,
    user_id: str,
    deck_id: str,
    card_ids: list[str],
    style: Optional[str],
    quality: Literal["simple", "advanced"],
    overwrite_existing: bool,
) -> None:
    async with session_factory() as db:
        user = await db.get(User, user_id)
        if user is None:
            deck_art_jobs.finish(job.job_id, "failed", error="User not found.")
            return
        await apply_global_settings(db, user)
        catalog = await build_user_card_catalog(db, user)
        style_instruction = (
            resolve_style_instruction([style], user.image_styles_catalog) if style else None
        )
        target_dir = deck_art_dir(user.id)
        rows = await db.execute(
            select(UserCard).where(UserCard.user_id == user.id, UserCard.card_id.in_(card_ids))
        )
        # The artwork an installed original shipped with stays; personal pictures can be redrawn.
        original_art: set[str] = set()
        for row in rows.scalars():
            card = catalog.get(row.card_id)
            if card is not None and _keeps_shipped_art(row, card):
                original_art.add(row.card_id)

        for card_id in card_ids:
            if deck_art_jobs.is_cancelled(job.job_id):
                deck_art_jobs.finish(job.job_id, "cancelled")
                return
            card = catalog.get(card_id)
            if card is None:
                job.failed += 1
                job.results.append(
                    CardArtItemResult(
                        card_id=card_id,
                        card_name=card_id,
                        status="failed",
                        error="Card definition not found.",
                    )
                )
                continue
            job.current_card_id = card.id
            job.current_card_name = card.name
            has_custom_art = bool(card.image_url) and (card.origin != "base" or card.personal_art)
            if has_custom_art and (not overwrite_existing or card.id in original_art):
                job.skipped += 1
                job.results.append(
                    CardArtItemResult(
                        card_id=card.id,
                        card_name=card.name,
                        status="skipped",
                        image_url=card.image_url,
                    )
                )
                continue
            result = await _generate_one_card(
                db,
                user,
                deck_id,
                card,
                style=style,
                style_instruction=style_instruction,
                quality=quality,
                target_dir=target_dir,
            )
            if result.status == "generated":
                job.completed += 1
            else:
                job.failed += 1
            job.results.append(result)
    deck_art_jobs.finish(job.job_id, "completed")


async def _run_deck_art_job(
    job_id: str,
    user_id: str,
    deck_id: str,
    card_ids: list[str],
    style: Optional[str],
    quality: Literal["simple", "advanced"],
    overwrite_existing: bool,
) -> None:
    job = deck_art_jobs.get(job_id)
    if job is None:
        return
    try:
        await _run_job_body(job, user_id, deck_id, card_ids, style, quality, overwrite_existing)
    except Exception as exc:
        logger.exception("Deck art job %s crashed", job_id, exc_info=exc)
        deck_art_jobs.finish(job_id, "failed", error=str(exc))


def launch_card_art_job(
    user_id: str,
    scope_id: str,
    card_ids: list[str],
    style: Optional[str],
    quality: Literal["simple", "advanced"],
    overwrite_existing: bool,
) -> DeckArtJobState:
    job = deck_art_jobs.create(user_id, scope_id, len(card_ids))
    task = asyncio.create_task(
        _run_deck_art_job(
            job.job_id,
            user_id,
            scope_id,
            card_ids,
            style,
            quality,
            overwrite_existing,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return job


@router.post("/{deck_id}/generate-images", status_code=202)
async def start_deck_image_generation(
    deck_id: str,
    payload: GenerateDeckImagesPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    deck = await owned_deck(db, deck_id, current_user)
    existing = deck_art_jobs.running_for_deck(current_user.id, deck.id)
    if existing is not None:
        return {"job": existing.model_dump()}

    card_ids = _unique_deck_card_ids(deck.cards)
    if not card_ids:
        raise HTTPException(
            status_code=400,
            detail="Add at least one card to this deck before generating images.",
        )

    ensure_t2i_ready(current_user, payload.quality)
    raw_style = payload.image_style if payload.image_style is not None else deck.image_style
    style = (raw_style or "").strip() or None
    if payload.image_style is not None and deck.image_style != style and not deck.source_hash:
        deck.image_style = style
        await db.commit()

    job = launch_card_art_job(
        current_user.id,
        deck.id,
        card_ids,
        style,
        payload.quality,
        payload.overwrite_existing,
    )
    return {"job": job.model_dump()}


@router.get("/{deck_id}/generate-images/status")
async def get_deck_image_generation_status(
    deck_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    deck = await owned_deck(db, deck_id, current_user)
    job = deck_art_jobs.latest_for_deck(current_user.id, deck.id)
    return {"job": job.model_dump() if job else None}


@router.post("/{deck_id}/generate-images/cancel")
async def cancel_deck_image_generation(
    deck_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    deck = await owned_deck(db, deck_id, current_user)
    job = deck_art_jobs.running_for_deck(current_user.id, deck.id)
    if job is not None:
        deck_art_jobs.request_cancel(job.job_id)
    latest = deck_art_jobs.latest_for_deck(current_user.id, deck.id)
    return {"job": latest.model_dump() if latest else None}
