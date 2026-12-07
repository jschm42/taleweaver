"""Character sheets: who a hero is (profile, portrait, vitals, attributes, talents, tags).

``normalize_sheet`` is the item-free sheet of a player's library character. The adventure's
characters are full sheets on top of it (``character.normalize_character``: starting items, EXP,
triggers), stored in ``AdventureTemplate.character_presets`` (``roster.py``).
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.engine.rules.talents import normalize_talents

DEFAULT_HERO_ID = "HERO"
# The stand-in protagonist of an adventure without characters (``roster.ghost_sheet``).
GHOST_HERO_ID = "GHOST"
MAX_TAGS = 12
ATTRIBUTES = ("strength", "dexterity", "intelligence", "wisdom", "charisma", "armor_class")
VITALS = ("hp", "stamina", "mana")
TEXT_LIMITS = {
    "name": 100,
    "role": 100,
    "teaser": 160,
    "description": 1000,
    "goal": 1000,
    "character": 1000,
    "appearance": 100,
    "voice": 50,
}
_IMAGE_PREFIXES = ("/data/", "assets/")
_ID_RE = re.compile(r"^[A-Z0-9_]{1,40}$")
_TAG_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_DEFAULT_ATTRIBUTE = 10
_DEFAULT_VITAL = 100
_MAX_ATTRIBUTE = 99
_MAX_VITAL = 9999


def normalize_tag(raw: Any) -> Optional[str]:
    tag = re.sub(r"\s+", "-", str(raw or "").strip().lower())
    return tag if _TAG_RE.match(tag) else None


def normalize_tags(raw: Any) -> list[str]:
    """Lower-case, unique tags in their given order (at most ``MAX_TAGS``)."""
    items = raw.split(",") if isinstance(raw, str) else raw
    tags: list[str] = []
    for tag in (normalize_tag(item) for item in (items if isinstance(items, list) else [])):
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:MAX_TAGS]


def normalize_preset_id(raw: Any) -> Optional[str]:
    """Upper-case character id; ``GHOST`` is reserved for the stand-in protagonist."""
    preset_id = re.sub(r"[\s-]+", "_", str(raw or "").strip().upper())
    if not _ID_RE.match(preset_id) or preset_id == GHOST_HERO_ID:
        return None
    return preset_id


def int_in(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


def _text(raw: Any, limit: int) -> str:
    return str(raw or "").strip()[:limit]


def _image(raw: Any) -> Optional[str]:
    url = str(raw or "").strip()
    if not url.startswith(_IMAGE_PREFIXES) or ".." in url:
        return None
    return url[:255]


def _actions(raw: Any) -> list[dict[str, Any]]:
    return [
        dict(entry) for entry in (raw if isinstance(raw, list) else []) if isinstance(entry, dict)
    ]


def normalize_sheet(raw: Any, sheet_id: Optional[str] = None) -> Optional[dict[str, Any]]:
    """A clean preset sheet, or ``None`` without a valid id or name."""
    if not isinstance(raw, dict):
        return None
    preset_id = sheet_id or normalize_preset_id(raw.get("id"))
    name = _text(raw.get("name"), TEXT_LIMITS["name"])
    if not preset_id or not name:
        return None
    sheet: dict[str, Any] = {"id": preset_id}
    sheet.update({key: _text(raw.get(key), limit) for key, limit in TEXT_LIMITS.items()})
    sheet["profile_image"] = _image(raw.get("profile_image"))
    sheet["tags"] = normalize_tags(raw.get("tags"))
    sheet.update(
        {key: int_in(raw.get(key), _DEFAULT_ATTRIBUTE, 1, _MAX_ATTRIBUTE) for key in ATTRIBUTES}
    )
    sheet.update({key: int_in(raw.get(key), _DEFAULT_VITAL, 0, _MAX_VITAL) for key in VITALS})
    sheet["talents"] = normalize_talents(raw.get("talents"))
    sheet["special_actions"] = _actions(raw.get("special_actions"))
    return sheet
