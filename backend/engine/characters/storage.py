"""Stores the adventure's hero data and mirrors it into ``original_manifest``."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.characters.presets import (
    normalize_kit_extras,
    normalize_presets,
    normalize_selection,
)

MANIFEST_KEYS = ("character_presets", "character_selection", "starting_kit_extras")


def hero_manifest_section(adventure: Any) -> dict[str, Any]:
    """The three manifest keys as stored on the template (normalized)."""
    presets = normalize_presets(getattr(adventure, "character_presets", None))
    return {
        "character_presets": presets,
        "character_selection": normalize_selection(
            getattr(adventure, "character_selection", None), presets
        ),
        "starting_kit_extras": normalize_kit_extras(
            getattr(adventure, "starting_kit_extras", None)
        ),
    }


def store_hero_data(
    adventure: Any,
    presets: Optional[Any] = None,
    selection: Optional[Any] = None,
    kit_extras: Optional[Any] = None,
) -> dict[str, Any]:
    """Normalizes and saves the given parts (``None`` keeps a part); returns all three."""
    if presets is not None:
        adventure.character_presets = normalize_presets(presets) or None
    if selection is not None:
        adventure.character_selection = selection
    if kit_extras is not None:
        adventure.starting_kit_extras = normalize_kit_extras(kit_extras) or None
    section = hero_manifest_section(adventure)
    adventure.character_selection = section["character_selection"]
    if isinstance(getattr(adventure, "original_manifest", None), dict):
        manifest = deepcopy(adventure.original_manifest)
        manifest.update(deepcopy(section))
        adventure.original_manifest = manifest
        flag_modified(adventure, "original_manifest")
    return section
