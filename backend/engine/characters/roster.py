"""The adventure's playable characters: the one way to read them.

An adventure stores its characters in ``character_presets`` (marked ``roster_version`` 2 in
``character_selection``). An adventure of the old hero model (not migrated yet, or imported
from an older file) still has a template protagonist; ``load_roster`` reads it as a
one-character adventure (plus its presets) through ``legacy_roster.upgrade_legacy_roster``.

Without any character the adventure cannot be started; a player may then start as the Ghost
(``ghost_sheet``). Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.character import TRIGGER_LIMITS, normalize_character
from backend.engine.characters.legacy_roster import (
    LEGACY_DEFAULT_PROTAGONIST,
    avatar_values,
    upgrade_legacy_roster,
)
from backend.engine.characters.presets import find_preset, hero_data, is_roster
from backend.engine.characters.sheet import ATTRIBUTES, GHOST_HERO_ID, VITALS
from backend.engine.characters.storage import store_roster
from backend.engine.manifest_apply.avatar import starting_stats
from backend.engine.rules.item_logic import normalize_equipment_keys

Roster = tuple[list[dict[str, Any]], dict[str, Any]]
_PROFILE_FIELDS = ("role", "description", "goal", "character", "appearance", "voice")
_GHOST = {
    "name": "Ghost",
    "role": "Wandering spirit",
    "teaser": "A nameless presence that slipped into this story.",
    "description": "A drifting soul with no past in this world, standing in for its missing hero.",
    "hp": 100,
    "stamina": 100,
    "mana": 0,
}


async def legacy_template_avatar(db: AsyncSession, template_id: str) -> Any:
    """The oldest ``Avatar`` row of the template: the protagonist of an old-model adventure."""
    from backend.models.avatar import Avatar

    result = await db.execute(
        select(Avatar)
        .where(Avatar.template_id == template_id)
        .order_by(Avatar.created_at.asc(), Avatar.id.asc())
        .limit(1)
    )
    return result.scalars().first()


def legacy_roster(adventure: Any, avatar: Any = None) -> Roster:
    """Characters of an old-model adventure from its avatar row or manifest protagonist."""
    manifest = getattr(adventure, "original_manifest", None) or {}
    protagonist = avatar_values(avatar) if avatar is not None else manifest.get("protagonist")
    if not isinstance(protagonist, dict) or not protagonist:
        protagonist = dict(LEGACY_DEFAULT_PROTAGONIST)
    return upgrade_legacy_roster(
        protagonist,
        getattr(adventure, "character_presets", None),
        getattr(adventure, "character_selection", None),
        getattr(adventure, "starting_kit_extras", None),
    )


async def load_roster(db: AsyncSession, adventure: Any) -> Roster:
    """``(characters, selection)``; an old-model adventure is read, not converted."""
    if is_roster(getattr(adventure, "character_selection", None)):
        return hero_data(adventure)
    return legacy_roster(adventure, await legacy_template_avatar(db, adventure.id))


async def ensure_roster(db: AsyncSession, adventure: Any) -> Roster:
    """Like ``load_roster``, but stores an old-model adventure as a roster first (no commit)."""
    if is_roster(getattr(adventure, "character_selection", None)):
        return hero_data(adventure)
    characters, selection = await load_roster(db, adventure)
    store_roster(adventure, characters, selection)
    return hero_data(adventure)


def update_character_now(
    adventure: Any, char_id: str, change: Callable[[dict[str, Any]], None]
) -> Optional[dict[str, Any]]:
    """``update_character`` for an adventure already stored as a roster."""
    characters, selection = hero_data(adventure)
    characters = deepcopy(characters)
    character = find_preset(characters, char_id)
    if character is None:
        return None
    change(character)
    store_roster(adventure, characters, selection)
    return find_preset(hero_data(adventure)[0], char_id)


async def update_character(
    db: AsyncSession, adventure: Any, char_id: str, change: Callable[[dict[str, Any]], None]
) -> Optional[dict[str, Any]]:
    """Applies ``change`` to one character and stores the roster; ``None`` if it is unknown."""
    await ensure_roster(db, adventure)
    return update_character_now(adventure, char_id, change)


def ghost_sheet() -> dict[str, Any]:
    """The plain stand-in protagonist: average attributes, no mana, no items, no portrait."""
    return normalize_character(dict(_GHOST), GHOST_HERO_ID) or {}


def _session_stats(sheet: dict[str, Any]) -> dict[str, Any]:
    stats = starting_stats(
        {"talents": sheet.get("talents") or [], "special_actions": sheet.get("special_actions")}
    )
    stats["tags"] = list(sheet.get("tags") or [])
    stats.update({key: sheet.get(key) or "" for key in TRIGGER_LIMITS})
    return stats


def sheet_to_session_avatar(
    sheet: dict[str, Any], user_id: str, template_id: str, kit: Optional[dict[str, Any]] = None
) -> Any:
    """A new session ``Avatar`` playing ``sheet``; ``kit`` replaces the sheet's own items.

    Items are bare ids here; the session start expands them from the template entities.
    """
    from backend.models.avatar import Avatar

    inventory = (kit or {}).get("inventory", sheet.get("starting_inventory")) or []
    equipment = (kit or {}).get("equipment", sheet.get("starting_equipment")) or {}
    values = {key: sheet.get(key) or None for key in _PROFILE_FIELDS}
    values.update({key: sheet.get(key, 10) for key in ATTRIBUTES})
    for vital in VITALS:
        values[vital] = values[f"max_{vital}"] = int(sheet.get(vital) or 0)
    return Avatar(
        user_id=user_id,
        template_id=template_id,
        name=sheet.get("name") or "Hero",
        profile_image=sheet.get("profile_image"),
        exp=int(sheet.get("exp") or 0),
        stats=_session_stats(sheet),
        inventory=list(inventory),
        equipment=normalize_equipment_keys(dict(equipment)),
        status_effects=[],
        **values,
    )
