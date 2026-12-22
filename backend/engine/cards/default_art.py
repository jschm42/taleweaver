"""Default artwork shipped with TaleWeaver for Core cards and starter decks.

Images live in ``default_art/<CARD_ID>.webp`` and ``default_art/decks/<key>.webp``.
Personal pictures stored on ``UserCard`` rows always take precedence over these defaults.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

DEFAULT_ART_DIR = Path(__file__).parent / "default_art"
DEFAULT_DECK_ART_DIR = DEFAULT_ART_DIR / "decks"
DEFAULT_ART_URL_PREFIX = "/card-art"

_CARD_ID_RE = re.compile(r"^[A-Z0-9_]+$")
_DECK_KEY_RE = re.compile(r"^[a-z0-9_]+$")
_STARTER_PREFIX = "STARTER_"
_STARTER_SUFFIXES = ("_STD", "_QUICK")


def starter_art_key(starter_id: str) -> Optional[str]:
    """Maps ``STARTER_EMBER_STD`` / ``STARTER_EMBER_QUICK`` to ``ember``."""
    if not starter_id.startswith(_STARTER_PREFIX):
        return None
    body = starter_id[len(_STARTER_PREFIX) :]
    for suffix in _STARTER_SUFFIXES:
        if body.endswith(suffix):
            key = body[: -len(suffix)].lower()
            return key if _DECK_KEY_RE.match(key) else None
    return None


def default_card_art_url(card_id: str) -> Optional[str]:
    """URL of the shipped default picture for ``card_id``, or None when absent."""
    if not _CARD_ID_RE.match(card_id):
        return None
    if not (DEFAULT_ART_DIR / f"{card_id}.webp").is_file():
        return None
    return f"{DEFAULT_ART_URL_PREFIX}/{card_id}.webp"


def default_deck_cover_url(starter_id: str) -> Optional[str]:
    """URL of the shipped default cover for a starter deck, or None when absent."""
    key = starter_art_key(starter_id)
    if key is None or not (DEFAULT_DECK_ART_DIR / f"{key}.webp").is_file():
        return None
    return f"{DEFAULT_ART_URL_PREFIX}/decks/{key}.webp"
