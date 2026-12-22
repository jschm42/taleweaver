"""Draft portraits of a new character that is not saved yet.

The hero selection draws a new character's portrait before the player decides to keep the
character. Drafts live in ``data/characters/<user_id>/drafts/``; keeping one moves it into the
user's portrait folder (``adopt_draft``), redrawing or leaving deletes it (``discard_draft``).
Drafts older than a day are pruned whenever the user draws a new one. The file handling is
shared with card artwork (``backend/utils/image_drafts.py``).
"""

from __future__ import annotations

from typing import Optional

from backend.engine.characters.library import PortraitError, portrait_dir
from backend.utils.image_drafts import (
    DRAFT_MAX_AGE_SECONDS,
    adopt_image_draft,
    discard_image_draft,
    drafts_folder,
    prune_image_drafts,
)


def draft_dir(user_id: str) -> str:
    """The user's drafts folder (created on demand)."""
    return drafts_folder(portrait_dir(user_id))


def discard_draft(user_id: str, url: Optional[str]) -> None:
    """Deletes a draft portrait and its thumbnail; nothing outside the drafts folder."""
    discard_image_draft(draft_dir(user_id), url)


def adopt_draft(user_id: str, url: Optional[str]) -> str:
    """Moves a draft into the user's portrait folder; returns the new ``/data/`` URL."""
    kept = adopt_image_draft(draft_dir(user_id), url, portrait_dir(user_id))
    if not kept:
        raise PortraitError("The portrait draft was not found.")
    return kept


def prune_drafts(user_id: str, max_age: float = DRAFT_MAX_AGE_SECONDS) -> None:
    """Deletes drafts that nobody kept (the player left the selection)."""
    prune_image_drafts(draft_dir(user_id), max_age)
