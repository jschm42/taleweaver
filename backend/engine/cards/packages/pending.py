"""Packages between the preview and the player's confirmation: uploads and library downloads.

They are kept as files in the player's own folder, so an import id only works for the player who
asked for the preview, and for one hour. The file name remembers where the package came from.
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
_SUFFIXES = {"imported": ".zip", "library": ".library.zip"}
_IMPORT_ID = re.compile(r"[0-9a-f]{32}")


def _folder(user_id: str) -> str:
    folder = assert_within_data_dir(os.path.join(deck_art_dir(user_id), "imports"))
    os.makedirs(folder, exist_ok=True)
    return folder


def _file(user_id: str, import_id: str) -> Optional[tuple[str, str]]:
    """The existing, unexpired file of an import id, and its origin."""
    if not _IMPORT_ID.fullmatch(import_id):
        return None
    folder = _folder(user_id)
    wanted = {import_id + suffix: origin for origin, suffix in _SUFFIXES.items()}
    limit = time.time() - MAX_AGE_SECONDS
    for entry in os.scandir(folder):
        origin = wanted.get(entry.name)
        if origin is not None and entry.is_file() and entry.stat().st_mtime >= limit:
            return entry.path, origin
    return None


def _prune(folder: str) -> None:
    """Deletes expired uploads, and the oldest ones beyond ``MAX_PENDING``."""
    files = [(entry.stat().st_mtime, entry.path) for entry in os.scandir(folder) if entry.is_file()]
    limit = time.time() - MAX_AGE_SECONDS
    for position, (changed, path) in enumerate(sorted(files, reverse=True)):
        if position >= MAX_PENDING or changed < limit:
            os.remove(assert_within_data_dir(path))


def keep_pending(user_id: str, data: bytes, origin: str = "imported") -> str:
    """Stores a checked package; returns its import id."""
    folder = _folder(user_id)
    import_id = uuid.uuid4().hex
    path = assert_within_data_dir(os.path.join(folder, import_id + _SUFFIXES[origin]))
    with open(path, "wb") as handle:
        handle.write(data)
    _prune(folder)
    return import_id


def load_pending(user_id: str, import_id: str) -> Optional[tuple[bytes, str]]:
    """The package of an import id and its origin (``imported`` or ``library``)."""
    found = _file(user_id, import_id)
    if not found:
        return None
    path, origin = found
    with open(path, "rb") as handle:
        return handle.read(), origin


def drop_pending(user_id: str, import_id: str) -> None:
    found = _file(user_id, import_id)
    if found:
        os.remove(found[0])
