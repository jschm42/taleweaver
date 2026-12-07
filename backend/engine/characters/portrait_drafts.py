"""Draft portraits of a new character that is not saved yet.

The hero selection draws a new character's portrait before the player decides to keep the
character. Drafts live in ``data/characters/<user_id>/drafts/``; keeping one moves it into the
user's portrait folder (``adopt_draft``), redrawing or leaving deletes it (``discard_draft``).
Only files inside the user's own drafts folder are ever moved or deleted; the image engine's
thumbnail (``<stem>_thumb<ext>``) goes along with its draft. Drafts older than a
day are pruned whenever the user draws a new one.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Optional

from backend.engine.characters.library import PortraitError, portrait_dir
from backend.utils.image_files import local_image_file
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url

DRAFT_MAX_AGE_SECONDS = 24 * 60 * 60


def draft_dir(user_id: str) -> str:
    """The user's drafts folder (created on demand)."""
    folder = assert_within_data_dir(os.path.join(portrait_dir(user_id), "drafts"))
    os.makedirs(folder, exist_ok=True)
    return folder


def _draft_path(user_id: str, url: Optional[str]) -> Optional[str]:
    """The local file of ``url`` when it is an image in the user's drafts folder."""
    path = local_image_file(url)
    if not path:
        return None
    folder = os.path.realpath(draft_dir(user_id))
    return path if os.path.dirname(os.path.realpath(path)) == folder else None


def _thumb_of(path: str) -> str:
    """The image engine's thumbnail next to ``path`` (``<stem>_thumb<ext>``)."""
    stem, ext = os.path.splitext(path)
    return f"{stem}_thumb{ext}"


def discard_draft(user_id: str, url: Optional[str]) -> None:
    """Deletes a draft portrait and its thumbnail; nothing outside the drafts folder."""
    path = _draft_path(user_id, url)
    if not path:
        return
    for file in (path, _thumb_of(path)):
        if os.path.isfile(file):
            os.remove(file)


def adopt_draft(user_id: str, url: Optional[str]) -> str:
    """Moves a draft into the user's portrait folder; returns the new ``/data/`` URL."""
    path = _draft_path(user_id, url)
    if not path:
        raise PortraitError("The portrait draft was not found.")
    ext = os.path.splitext(path)[1].lower()
    target = assert_within_data_dir(os.path.join(portrait_dir(user_id), f"{uuid.uuid4().hex}{ext}"))
    os.replace(path, target)
    if os.path.isfile(_thumb_of(path)):
        os.replace(_thumb_of(path), _thumb_of(target))
    return local_path_to_data_url(target)


def prune_drafts(user_id: str, max_age: float = DRAFT_MAX_AGE_SECONDS) -> None:
    """Deletes drafts that nobody kept (the player left the selection)."""
    folder = draft_dir(user_id)
    limit = time.time() - max_age
    for entry in os.scandir(folder):
        if entry.is_file() and entry.stat().st_mtime < limit:
            os.remove(assert_within_data_dir(entry.path))
