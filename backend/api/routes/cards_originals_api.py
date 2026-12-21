"""Core and installed cards: read-only originals with a personal picture, and copies of any card."""

from __future__ import annotations

from typing import Any, Optional

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import build_user_card_catalog, card_item_payload
from backend.api.routes.cards_designer_api import adopt_art_draft, card_usage, owned_card_row
from backend.core.auth import get_current_user
from backend.core.content_credits import resolve_content_credits
from backend.core.database import get_db
from backend.engine.cards.art import MAX_PROMPT_CHARS, copy_card_art, remove_card_art
from backend.engine.cards.card_generator import slugify_card_id
from backend.engine.cards.models import CardDefinition
from backend.engine.cards.packages.provenance import OWN_PROMPT_KEY, card_status, source_of_copy
from backend.engine.cards.rules_text import render_rules_text
from backend.models.user import User
from backend.models.user_card import UserCard

router = APIRouter()


class CardArtworkPayload(BaseModel):
    """The player's own picture for an original that has none."""

    image_prompt: Optional[str] = Field(default=None, max_length=MAX_PROMPT_CHARS)
    image_style: Optional[str] = Field(default=None, max_length=200)
    art_draft_url: Optional[str] = Field(default=None, max_length=500)


async def _original(
    db: AsyncSession, card_id: str, user: User
) -> tuple[CardDefinition, Optional[UserCard]]:
    """The locked card and its row; 404 for unknown cards, 409 when it takes no own picture."""
    card = (await build_user_card_catalog(db, user)).get(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    row = await owned_card_row(db, card_id, user)
    status = await run_in_threadpool(card_status, row, card)
    if not status.locked:
        raise HTTPException(status_code=409, detail="This is your own card. Edit it directly.")
    if not status.art_editable:
        raise HTTPException(
            status_code=403,
            detail="The artwork belongs to the original. Make a copy to change it.",
        )
    return card, row


@router.put("/{card_id}/artwork")
async def set_personal_artwork(
    card_id: str,
    payload: CardArtworkPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Store the player's own picture of an original; only those of core cards travel, in own decks."""
    card, row = await _original(db, card_id, current_user)
    if row is None:
        row = UserCard(
            id=str(uuid6.uuid7()),
            user_id=current_user.id,
            card_id=card_id,
            set_label=card.set_id,
            definition={},
            origin="base",
        )
        db.add(row)
    prompt = (payload.image_prompt or "").strip()
    row.definition = {**(row.definition or {}), OWN_PROMPT_KEY: prompt or None}
    row.image_style = (payload.image_style or "").strip() or None
    old_image_url = row.image_url
    new_image_url = adopt_art_draft(current_user, payload.art_draft_url)
    if new_image_url:
        row.image_url = new_image_url
    await db.commit()
    if new_image_url and old_image_url:
        remove_card_art(current_user.id, old_image_url)
    catalog = await build_user_card_catalog(db, current_user)
    return card_item_payload(catalog[card_id], await card_usage(db, current_user, card_id), row=row)


@router.post("/{card_id}/duplicate", status_code=201)
async def duplicate_card(
    card_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """An own card to change freely; a copy of a foreign work names its source."""
    catalog = await build_user_card_catalog(db, current_user)
    source = catalog.get(card_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    source_row = await owned_card_row(db, card_id, current_user)

    dup = source.model_copy(
        deep=True,
        update={
            "id": slugify_card_id(source.name, set(catalog.keys())),
            "name": f"{source.name} (Copy)"[:80],
            "set_id": "OWN" if source.origin == "base" else source.set_id,
            "origin": "own",
            "author": current_user.username,
            "version": "1.0",
            "based_on": source_of_copy(source_row, source),
            "image_url": copy_card_art(current_user.id, source.image_url),
        },
    )
    if source.origin == "base":
        credits = resolve_content_credits(current_user.game_settings)
        dup.copyright = credits.copyright or None
        dup.license = credits.license or None
        dup.license_url = credits.license_url or None
    dup.rules_text = render_rules_text(dup)
    row = UserCard(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        card_id=dup.id,
        set_label=dup.set_id,
        definition=dup.model_dump(mode="json", exclude={"image_url"}),
        origin="own",
        image_style=dup.image_style,
        image_url=dup.image_url,
    )
    db.add(row)
    await db.commit()
    return card_item_payload(dup, [], row=row)
