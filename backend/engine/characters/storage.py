"""Stores the adventure's characters and mirrors them into ``original_manifest``.

Storing always writes a roster (``roster_version`` 2): the legacy ``starting_kit_extras`` column
is cleared and the manifest's ``protagonist`` block becomes a read-only copy of the preselected
character, for readers of the manifest and older TaleWeaver versions.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.characters.character import TRIGGER_LIMITS
from backend.engine.characters.presets import (
    ROSTER_VERSION,
    find_preset,
    hero_data,
    normalize_presets,
)

MANIFEST_KEYS = ("character_presets", "character_selection")
STATS_KEYS = ("talents", "special_actions", "tags", *TRIGGER_LIMITS)


def protagonist_block(character: Optional[dict[str, Any]]) -> dict[str, Any]:
    """The legacy manifest ``protagonist`` shape of a character (empty without one)."""
    if not character:
        return {}
    block = {key: deepcopy(value) for key, value in character.items() if key != "id"}
    block["inventory"] = list(character["starting_inventory"])
    block["equipment"] = dict(character["starting_equipment"])
    for vital in ("hp", "stamina", "mana"):
        block[f"max_{vital}"] = character[vital]
    # Older readers take talents, actions, tags and triggers from the avatar's ``stats``.
    block["stats"] = {key: deepcopy(character[key]) for key in STATS_KEYS if key in character}
    return block


def hero_manifest_section(adventure: Any) -> dict[str, Any]:
    """The manifest keys as stored on the template (normalized)."""
    presets, selection = hero_data(adventure)
    return {"character_presets": presets, "character_selection": selection}


def mirrored_manifest(manifest: dict[str, Any], section: dict[str, Any]) -> dict[str, Any]:
    """A copy of ``manifest`` holding the roster ``section`` (``store_roster``, the migration)."""
    result = deepcopy(manifest)
    result.update(deepcopy(section))
    result.pop("starting_kit_extras", None)
    default_id = section["character_selection"]["default_hero_id"]
    result["protagonist"] = protagonist_block(find_preset(section["character_presets"], default_id))
    return result


def store_roster(
    adventure: Any, characters: Optional[Any] = None, selection: Optional[Any] = None
) -> dict[str, Any]:
    """Normalizes and saves the given parts (``None`` keeps a part); returns both."""
    if characters is not None:
        adventure.character_presets = normalize_presets(characters) or None
    raw = selection if selection is not None else getattr(adventure, "character_selection", None)
    adventure.character_selection = {**(raw or {}), "roster_version": ROSTER_VERSION}
    adventure.starting_kit_extras = None
    section = hero_manifest_section(adventure)
    adventure.character_selection = section["character_selection"]
    if isinstance(getattr(adventure, "original_manifest", None), dict):
        adventure.original_manifest = mirrored_manifest(adventure.original_manifest, section)
        flag_modified(adventure, "original_manifest")
    return section
