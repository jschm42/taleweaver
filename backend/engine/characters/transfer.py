"""Hero data across ``.adz`` export/import, cloning and manifest apply.

The three keys live in the manifest's ``adventure`` block like the cut-scenes. Preset portraits
travel as ``assets/`` files: localized on export, mapped back to the extracted files on import
(other URLs are dropped), rewritten to the clone's folder on a copy.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Optional

from backend.engine.characters.presets import (
    normalize_kit_extras,
    normalize_presets,
    normalize_selection,
)

HERO_KEYS = ("character_presets", "character_selection", "starting_kit_extras")


def _map_portraits(presets: Any, mapper: Callable[[str], Any]) -> list[dict[str, Any]]:
    result = normalize_presets(presets)
    for preset in (p for p in result if p["profile_image"]):
        preset["profile_image"] = mapper(preset["profile_image"])
    return result


def export_hero_section(adventure: Any, localize: Callable[[str], Any]) -> dict[str, Any]:
    """The manifest keys of the template, portraits localized for the bundle."""
    presets = normalize_presets(getattr(adventure, "character_presets", None))
    return {
        "character_presets": _map_portraits(presets, localize),
        "character_selection": normalize_selection(
            getattr(adventure, "character_selection", None), presets
        ),
        "starting_kit_extras": normalize_kit_extras(
            getattr(adventure, "starting_kit_extras", None)
        ),
    }


def _apply(adventure: Any, presets: list[dict[str, Any]], selection: Any, extras: Any) -> None:
    adventure.character_presets = presets or None
    adventure.character_selection = normalize_selection(selection, presets)
    adventure.starting_kit_extras = normalize_kit_extras(extras) or None


def import_hero_section(
    adventure: Any, block: dict[str, Any], asset_mapping: dict[str, str]
) -> None:
    """Import: presets whose portrait came with the bundle keep it at its new path."""
    presets = _map_portraits(block.get("character_presets"), asset_mapping.get)
    _apply(adventure, presets, block.get("character_selection"), block.get("starting_kit_extras"))


def clone_hero_section(source: Any, target: Any, rewrite: Callable[[str], Any]) -> None:
    presets = _map_portraits(getattr(source, "character_presets", None), rewrite)
    _apply(
        target,
        presets,
        getattr(source, "character_selection", None),
        getattr(source, "starting_kit_extras", None),
    )


def _keep_known_portraits(current: Any, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stored = {p["id"]: p["profile_image"] for p in normalize_presets(current)}
    for preset in (p for p in incoming if not p["profile_image"]):
        preset["profile_image"] = stored.get(preset["id"])
    return incoming


def apply_manifest_hero_section(adventure: Any, read: Callable[[str], Optional[Any]]) -> None:
    """Manifest apply: keys the manifest carries replace the stored ones; others stay.

    A preset without a portrait keeps the one stored for its id, so re-applying a manifest
    does not lose drawn portraits.
    """
    raw_presets, selection, extras = (read(key) for key in HERO_KEYS)
    if raw_presets is not None:
        incoming = normalize_presets(raw_presets)
        adventure.character_presets = (
            _keep_known_portraits(adventure.character_presets, incoming) or None
        )
    presets = normalize_presets(adventure.character_presets)
    if selection is not None:
        adventure.character_selection = normalize_selection(selection, presets)
    if extras is not None:
        adventure.starting_kit_extras = normalize_kit_extras(extras) or None
