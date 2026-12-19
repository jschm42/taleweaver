"""Draft images: generated files the user may still keep or throw away.

Drafts of one kind live in a ``drafts`` folder of the user's image folder. Keeping one moves it
out of there under a new name, discarding deletes it. Only image files directly inside the given
drafts folder are ever moved or deleted; the image engine's thumbnail (``<stem>_thumb<ext>``)
goes along with its image.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Optional

from backend.utils.image_files import local_image_file
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url

DRAFT_MAX_AGE_SECONDS = 24 * 60 * 60


def drafts_folder(image_dir: str) -> str:
    """The drafts folder inside ``image_dir`` (created on demand)."""
    folder = assert_within_data_dir(os.path.join(image_dir, "drafts"))
    os.makedirs(folder, exist_ok=True)
    return folder


def thumb_of(path: str) -> str:
    """The image engine's thumbnail next to ``path`` (``<stem>_thumb<ext>``)."""
    stem, ext = os.path.splitext(path)
    return f"{stem}_thumb{ext}"


def _draft_path(folder: str, url: Optional[str]) -> Optional[str]:
    """The local file of ``url`` when it is an image directly inside ``folder``."""
    path = local_image_file(url)
    if not path:
        return None
    return path if os.path.dirname(os.path.realpath(path)) == os.path.realpath(folder) else None


def discard_image_draft(folder: str, url: Optional[str]) -> None:
    """Deletes a draft and its thumbnail; nothing outside ``folder``."""
    path = _draft_path(folder, url)
    if not path:
        return
    for file in (path, thumb_of(path)):
        if os.path.isfile(file):
            os.remove(file)


def adopt_image_draft(folder: str, url: Optional[str], target_dir: str) -> Optional[str]:
    """Moves a draft into ``target_dir``; returns its new ``/data/`` URL, None if not found."""
    path = _draft_path(folder, url)
    if not path:
        return None
    ext = os.path.splitext(path)[1].lower()
    target = assert_within_data_dir(os.path.join(target_dir, f"{uuid.uuid4().hex}{ext}"))
    os.replace(path, target)
    if os.path.isfile(thumb_of(path)):
        os.replace(thumb_of(path), thumb_of(target))
    return local_path_to_data_url(target)


def prune_image_drafts(folder: str, max_age: float = DRAFT_MAX_AGE_SECONDS) -> None:
    """Deletes drafts that nobody kept (the user left the page)."""
    limit = time.time() - max_age
    for entry in os.scandir(folder):
        if entry.is_file() and entry.stat().st_mtime < limit:
            os.remove(assert_within_data_dir(entry.path))
