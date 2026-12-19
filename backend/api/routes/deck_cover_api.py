"""Cover images of a deck: own 2:3 images, generated or uploaded, as drafts first.

* ``POST /decks/cover/suggest-prompt`` writes or improves the image prompt (small model).
* ``POST /decks/cover/draft`` draws a 2:3 draft from the prompt or the deck's texts.
* ``POST /decks/cover/upload`` crops an uploaded image to 2:3 and stores it as a draft.

Drafts share the card artwork's drafts folder, so ``POST /cards/art/discard`` deletes them.
Saving the deck with ``cover`` (``decks_api.py``) applies the choice with ``apply_deck_cover``.
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.api.routes.cards_art_draft_api import draw_art_draft, write_art_prompt
from backend.core.auth import get_current_user
from backend.engine.cards.art import (
    MAX_PROMPT_CHARS,
    card_art_draft_dir,
    deck_art_dir,
    remove_card_art,
)
from backend.engine.cards.deck_cover import (
    MAX_COVER_BYTES,
    CoverError,
    CoverSource,
    deck_cover_description,
    deck_cover_prompt,
    store_cover_upload,
)
from backend.models.user import User
from backend.models.user_card_deck import UserCardDeck
from backend.utils.image_drafts import adopt_image_draft, prune_image_drafts

router = APIRouter()

MAX_CARD_NAMES = 8


class DeckCoverChoice(BaseModel):
    """The cover picked in the deck editor. ``image`` without a draft keeps the stored image."""

    source: CoverSource = "auto"
    card_id: Optional[str] = Field(default=None, max_length=80)
    draft_url: Optional[str] = Field(default=None, max_length=500)


class DeckCoverSubject(BaseModel):
    """The parts of the unsaved deck the cover is based on."""

    name: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=500)
    card_names: list[str] = Field(default_factory=list, max_length=MAX_CARD_NAMES)
    image_prompt: str = Field(default="", max_length=MAX_PROMPT_CHARS)

    def text(self) -> str:
        names = [name.strip()[:80] for name in self.card_names if name.strip()]
        return deck_cover_description(
            self.name.strip() or "Untitled deck", self.description.strip(), names
        )


class DeckCoverDraftPayload(DeckCoverSubject):
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"


def apply_deck_cover(
    row: UserCardDeck, user: User, choice: DeckCoverChoice, card_ids: set[str]
) -> Optional[str]:
    """Writes the choice to the deck; returns the URL of an own image it no longer uses.

    The caller deletes that file with ``remove_card_art`` after the commit.
    """
    previous = row.cover_image_url
    if choice.source == "image":
        if choice.draft_url:
            row.cover_image_url = _adopt_cover(user, choice.draft_url)
        elif not previous:
            raise HTTPException(status_code=400, detail="Generate or upload a cover image first.")
        row.cover_card_id = None
        return previous if previous != row.cover_image_url else None
    if choice.source == "card" and choice.card_id not in card_ids:
        raise HTTPException(status_code=400, detail="The cover card is not in this deck.")
    row.cover_card_id = choice.card_id if choice.source == "card" else None
    row.cover_image_url = None
    return previous


def _adopt_cover(user: User, draft_url: str) -> str:
    url = adopt_image_draft(card_art_draft_dir(user.id), draft_url, deck_art_dir(user.id))
    if not url:
        raise HTTPException(
            status_code=400, detail="The chosen cover image no longer exists. Create a new one."
        )
    return url


def drop_cover_file(user: User, url: Optional[str]) -> None:
    """Deletes an own cover image no deck shows any more."""
    if url:
        remove_card_art(user.id, url)


@router.post("/cover/suggest-prompt")
async def suggest_deck_cover_prompt(
    payload: DeckCoverSubject,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    prompt = await write_art_prompt(
        current_user,
        prompt=payload.image_prompt.strip(),
        name=payload.name.strip() or "Untitled deck",
        description=payload.text(),
        target_type="deck cover",
    )
    return {"prompt": prompt}


@router.post("/cover/draft")
async def draw_deck_cover_draft(
    payload: DeckCoverDraftPayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    url = await draw_art_draft(
        current_user,
        deck_cover_prompt(payload.image_prompt.strip() or payload.text()),
        style=payload.image_style,
        quality=payload.quality,
    )
    return {"image_url": url}


@router.post("/cover/upload")
async def upload_deck_cover_draft(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    folder = card_art_draft_dir(current_user.id)
    prune_image_drafts(folder)
    data = await file.read(MAX_COVER_BYTES + 1)
    try:
        url = await run_in_threadpool(store_cover_upload, folder, data)
    except CoverError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"image_url": url}
