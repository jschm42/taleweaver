"""Characters across ``.adz`` export/import and cloning.

The keys live in the manifest's ``adventure`` block like the cut-scenes. Character portraits
travel as ``assets/`` files: localized on export, mapped back to the extracted files on import
(other URLs are dropped), rewritten to the clone's folder on a copy. An older file may still
carry ``starting_kit_extras``; the importer passes it to the manifest applier, which folds it
into the characters (``legacy_roster``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.engine.characters.presets import normalize_presets, normalize_selection

HERO_KEYS = ("character_presets", "character_selection")
LEGACY_HERO_KEYS = (*HERO_KEYS, "starting_kit_extras")


def map_portraits(characters: Any, mapper: Callable[[str], Any]) -> list[dict[str, Any]]:
    result = normalize_presets(characters)
    for character in (c for c in result if c["profile_image"]):
        character["profile_image"] = mapper(character["profile_image"])
    return result


def export_hero_section(
    characters: list[dict[str, Any]], selection: dict[str, Any], localize: Callable[[str], Any]
) -> dict[str, Any]:
    """The manifest keys of a roster, portraits localized for the bundle."""
    presets = map_portraits(characters, localize)
    return {
        "character_presets": presets,
        "character_selection": normalize_selection(selection, presets),
    }


def import_hero_section(block: dict[str, Any], asset_mapping: dict[str, str]) -> dict[str, Any]:
    """Import: the hero keys of the file for the manifest applier, portraits at their new path.

    A roster file's characters keep the portraits that came with the bundle; a legacy file's
    keys stay raw (the applier converts them, the protagonist portrait maps on its own).
    """
    section: dict[str, Any] = {
        key: block.get(key) for key in LEGACY_HERO_KEYS if block.get(key) is not None
    }
    if isinstance(section.get("character_presets"), list):
        section["character_presets"] = [
            {**entry, "profile_image": asset_mapping.get(str(entry.get("profile_image") or ""))}
            if isinstance(entry, dict)
            else entry
            for entry in section["character_presets"]
        ]
    return section


def clone_hero_section(
    characters: list[dict[str, Any]],
    selection: dict[str, Any],
    target: Any,
    rewrite: Callable[[str], Any],
) -> None:
    """Copies a roster onto the clone with the portraits in the clone's folder."""
    from backend.engine.characters.storage import store_roster

    store_roster(target, map_portraits(characters, rewrite), selection)
