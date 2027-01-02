"""The avatar data scripts see as ``tw.player``: vitals, inventory and the hero's profile.

Every place that builds a ``GameContext`` from an avatar uses ``script_avatar_data`` so the
profile members (role, tags, attributes, talents, ...) are the same everywhere.
"""

from __future__ import annotations

from typing import Any

from backend.engine.characters.sheet import ATTRIBUTES
from backend.engine.rules.item_logic import normalize_equipment_keys

_PROFILE_FIELDS = ("role", "description", "goal", "character", "appearance")
_PERSONA_FIELDS = ("character", "goal")


def _talents(stats: dict[str, Any]) -> list[dict[str, str]]:
    unlocked = stats.get("unlocked_talents")
    talents = [t for t in (stats.get("talents") or []) if isinstance(t, dict) and t.get("id")]
    if isinstance(unlocked, list):
        talents = [t for t in talents if t["id"] in unlocked]
    return [{"id": str(t["id"]), "name": str(t.get("name") or t["id"])} for t in talents]


def protagonist_persona(avatar: Any) -> dict[str, str]:
    """The hero's personality and goal for a narration prompt, without empty texts."""
    texts = {
        key: " ".join(str(getattr(avatar, key, None) or "").split()) for key in _PERSONA_FIELDS
    }
    return {key: text for key, text in texts.items() if text}


def script_avatar_data(avatar: Any) -> dict[str, Any]:
    stats = dict(getattr(avatar, "stats", None) or {})
    data: dict[str, Any] = {
        "name": getattr(avatar, "name", None) or "Protagonist",
        "hp": getattr(avatar, "hp", 0) or 0,
        "max_hp": getattr(avatar, "max_hp", 0) or 0,
        "mana": getattr(avatar, "mana", 0) or 0,
        "max_mana": getattr(avatar, "max_mana", 0) or 0,
        "stamina": getattr(avatar, "stamina", 0) or 0,
        "max_stamina": getattr(avatar, "max_stamina", 0) or 0,
        "xp": getattr(avatar, "exp", 0) or 0,
        "inventory": list(getattr(avatar, "inventory", None) or []),
        "equipment": normalize_equipment_keys(getattr(avatar, "equipment", None) or {}),
        "status_effects": list(getattr(avatar, "status_effects", None) or []),
        "tags": [str(tag) for tag in (stats.get("tags") or [])],
        "talents": _talents(stats),
    }
    data.update({key: str(getattr(avatar, key, None) or "") for key in _PROFILE_FIELDS})
    data.update({key: getattr(avatar, key, 10) for key in ATTRIBUTES})
    return data
