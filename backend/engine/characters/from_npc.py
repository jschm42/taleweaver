"""A library character made from an adventure NPC (docs/specs/selectable_protagonists.md, 6.3).

Everything that only works inside the adventure stays behind: inventory, scene, relations,
triggers and special attacks (their scripts and conditions name the adventure's entities).
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.library import library_sheet
from backend.engine.characters.sheet import TEXT_LIMITS
from backend.engine.combat.npc_attack import AC_COLUMN, NPC_STAT_COLUMNS, armor_class_value
from backend.engine.party.companion_config import companion_config

_PROFILE_FIELDS = ("name", "description", "goal", "character", "appearance", "voice")
_VITALS = ("hp", "stamina", "mana")
SPECIAL_ATTACKS_LEFT_OUT = "Special attacks were not copied: they belong to the adventure."


def _metadata(npc: Any) -> dict[str, Any]:
    return npc.metadata_json if isinstance(npc.metadata_json, dict) else {}


def _teaser(description: str) -> str:
    """The description on one line, cut at a word to the teaser's length."""
    text = " ".join(description.split())
    limit = TEXT_LIMITS["teaser"]
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rsplit(' ', 1)[0].rstrip(' ,;:-')}…"


def _vital(npc: Any, key: str) -> Optional[int]:
    maximum: Optional[int] = getattr(npc, f"max_{key}")
    current: Optional[int] = getattr(npc, key)
    return current if maximum is None else maximum


def sheet_from_npc(npc: Any, character_id: str) -> Optional[dict[str, Any]]:
    """The NPC (a ``WorldEntity``) as a library sheet (without portrait), or None without a usable name.

    The NPC's attribute columns hold absolute scores despite their ``stat_modifier_`` names;
    only the armor class is stored as a modifier.
    """
    tags = [npc.npc_type] if npc.npc_type else []
    if companion_config(_metadata(npc)):
        tags.append("companion")
    raw: dict[str, Any] = {key: getattr(npc, key) for key in _PROFILE_FIELDS}
    raw.update({key: _vital(npc, key) for key in _VITALS})
    raw.update({key: getattr(npc, column) for key, column in NPC_STAT_COLUMNS.items()})
    raw["armor_class"] = armor_class_value(getattr(npc, AC_COLUMN))
    raw["teaser"] = _teaser(str(npc.description or ""))
    raw["tags"] = tags
    return library_sheet(raw, character_id)


def copy_warnings(npc: Any) -> list[str]:
    """What the author should know was left out of the copy."""
    return [SPECIAL_ATTACKS_LEFT_OUT] if _metadata(npc).get("special_actions") else []
