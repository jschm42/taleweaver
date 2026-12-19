"""Uploaded packages between the preview and the player's confirmation.

They are kept as files in the player's own folder, so an import id only works for the player who
uploaded the package, and for one hour.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from typing import Optional

from backend.engine.cards.art import deck_art_dir
from backend.utils.path_security import assert_within_data_dir

MAX_AGE_SECONDS = 60 * 60
MAX_PENDING = 3
_IMPORT_ID = re.compile(r"[0-9a-f]{32}")


def _folder(user_id: str) -> str:
    folder = assert_within_data_dir(os.path.join(deck_art_dir(user_id), "imports"))
    os.makedirs(folder, exist_ok=True)
    return folder


def _file(user_id: str, import_id: str) -> Optional[str]:
    """The existing, unexpired file of an import id."""
    if not _IMPORT_ID.fullmatch(import_id):
        return None
    path = assert_within_data_dir(os.path.join(_folder(user_id), f"{import_id}.zip"))
    if not os.path.isfile(path) or os.path.getmtime(path) < time.time() - MAX_AGE_SECONDS:
        return None
    return path


def _prune(folder: str) -> None:
    """Deletes expired uploads, and the oldest ones beyond ``MAX_PENDING``."""
    files = [(entry.stat().st_mtime, entry.path) for entry in os.scandir(folder) if entry.is_file()]
    limit = time.time() - MAX_AGE_SECONDS
    for position, (changed, path) in enumerate(sorted(files, reverse=True)):
        if position >= MAX_PENDING or changed < limit:
            os.remove(assert_within_data_dir(path))


def keep_pending(user_id: str, data: bytes) -> str:
    """Stores a checked package; returns its import id."""
    folder = _folder(user_id)
    import_id = uuid.uuid4().hex
    with open(assert_within_data_dir(os.path.join(folder, f"{import_id}.zip")), "wb") as handle:
        handle.write(data)
    _prune(folder)
    return import_id


def load_pending(user_id: str, import_id: str) -> Optional[bytes]:
    path = _file(user_id, import_id)
    if not path:
        return None
    with open(path, "rb") as handle:
        return handle.read()


def drop_pending(user_id: str, import_id: str) -> None:
    path = _file(user_id, import_id)
    if path:
        os.remove(path)
