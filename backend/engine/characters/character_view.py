"""An ``Avatar``-shaped view of one character, for the editor code that edits the protagonist.

The editor writers (profile fields, vitals, items, talents, actions, triggers, AI fixes, item
renames) were written against the template ``Avatar`` row. ``CharacterAvatar`` offers the same
attributes over a character sheet; every attribute assignment is written straight back to the
adventure's roster (``roster.update_character_now``), so the writers keep their logic. Changes
inside a mutable value only count once it is assigned again (as with SQLAlchemy JSON columns).

``mark_modified`` replaces ``flag_modified`` where the object may be such a view.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.characters.character import TRIGGER_LIMITS
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import ensure_roster, update_character_now
from backend.engine.characters.sheet import ATTRIBUTES, VITALS

_PLAIN = (
    "name", "role", "description", "goal", "character", "appearance", "voice", "profile_image",
    "exp", "teaser", *ATTRIBUTES,
)  # fmt: skip
_STATS_KEYS = ("talents", "special_actions", "tags", *TRIGGER_LIMITS)
_MAX_VITALS = {f"max_{vital}": vital for vital in VITALS}


def _stats_of(sheet: dict[str, Any]) -> dict[str, Any]:
    stats = {key: deepcopy(sheet.get(key)) for key in _STATS_KEYS}
    stats["unlocked_talents"] = [
        t["id"] for t in sheet.get("talents") or [] if not t.get("is_locked")
    ]
    stats["unlocked_actions"] = [
        a["id"] for a in sheet.get("special_actions") or [] if not a.get("is_locked")
    ]
    return stats


def _sheet_changes(name: str, value: Any) -> dict[str, Any]:
    """The sheet keys an avatar attribute assignment changes."""
    if name in _PLAIN:
        return {name: value}
    if name in VITALS or name in _MAX_VITALS:
        return {_MAX_VITALS.get(name, name): value}
    if name == "inventory":
        return {"starting_inventory": list(value or [])}
    if name == "equipment":
        return {"starting_equipment": dict(value or {})}
    if name == "stats":
        stats = value if isinstance(value, dict) else {}
        return {key: deepcopy(stats[key]) for key in _STATS_KEYS if key in stats}
    return {}


class CharacterAvatar:
    """Avatar-like attributes of one character; assignments update the roster."""

    def __init__(self, adventure: Any, sheet: dict[str, Any]) -> None:
        object.__setattr__(self, "_adventure", adventure)
        object.__setattr__(self, "_sheet", deepcopy(sheet))
        object.__setattr__(self, "status_effects", [])

    @property
    def id(self) -> str:
        hero_id: str = self._sheet["id"]
        return hero_id

    @property
    def template_id(self) -> Optional[str]:
        return getattr(self._adventure, "id", None)

    def __getattr__(self, name: str) -> Any:
        sheet = object.__getattribute__(self, "_sheet")
        if name in _PLAIN:
            return sheet.get(name)
        if name in VITALS or name in _MAX_VITALS:
            return sheet.get(_MAX_VITALS.get(name, name))
        if name == "inventory":
            return list(sheet.get("starting_inventory") or [])
        if name == "equipment":
            return dict(sheet.get("starting_equipment") or {})
        if name == "stats":
            return _stats_of(sheet)
        raise AttributeError(name)

    def __setattr__(self, name: str, value: Any) -> None:
        changes = _sheet_changes(name, value)
        if not changes:
            object.__setattr__(self, name, value)
            return

        def _apply(character: dict[str, Any]) -> None:
            character.update(changes)

        stored = update_character_now(self._adventure, self._sheet["id"], _apply)
        if stored is not None:
            object.__setattr__(self, "_sheet", deepcopy(stored))


def mark_modified(instance: Any, key: str) -> None:
    """``flag_modified`` for ORM rows; a ``CharacterAvatar`` already stored the change."""
    if not isinstance(instance, CharacterAvatar):
        flag_modified(instance, key)


async def character_avatar(
    db: AsyncSession, adventure: Any, character_id: Optional[str] = None
) -> Optional[CharacterAvatar]:
    """The named character (else the preselected one) as an avatar view; ``None`` without any.

    An adventure of the old hero model is stored as a roster first.
    """
    if adventure is None:
        return None
    characters, selection = await ensure_roster(db, adventure)
    sheet = find_preset(characters, character_id) if character_id else None
    sheet = sheet or find_preset(characters, selection["default_hero_id"])
    return CharacterAvatar(adventure, sheet) if sheet else None
