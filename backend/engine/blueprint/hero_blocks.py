"""Selectable heroes in the blueprint merge: ``[Hero]`` presets, ``[Kit]`` and the default hero.

``[Hero]`` blocks (every ``[Protagonist]`` after the first) go to ``character_presets`` like other
collections; this module supplies the entry for a hero the LLM dropped and applies the two
blocks that address the manifest root.
"""

from __future__ import annotations

from typing import Any

from backend.engine.blueprint.models import Blueprint, BlueprintBlock

# Default-hero keys of ``[Protagonist]`` that live in ``character_selection``.
_DEFAULT_HERO_FIELDS = {"tags": "default_tags", "teaser": "default_teaser"}


def default_hero(block: BlueprintBlock) -> dict[str, Any]:
    """A preset entry for a ``[Hero]`` the generated world lacks."""
    return {
        "id": block.ref,
        "name": block.name or block.ref.replace("_", " ").title(),
        "description": block.description,
    }


def move_default_hero_fields(manifest: dict[str, Any]) -> None:
    """``tags`` / ``teaser`` of the default hero go into ``character_selection``."""
    protagonist = manifest.get("protagonist")
    if not isinstance(protagonist, dict):
        return
    moved = {
        target: protagonist.pop(source)
        for source, target in _DEFAULT_HERO_FIELDS.items()
        if source in protagonist
    }
    if not moved:
        return
    selection = manifest.get("character_selection")
    if not isinstance(selection, dict):
        selection = {}
        manifest["character_selection"] = selection
    selection.update(moved)


def hero_choice_implied(manifest: dict[str, Any], blueprint: Blueprint) -> None:
    """Several ``[Protagonist]`` blocks without ``hero_selection`` mean the player chooses."""
    if not blueprint.of_kind("hero"):
        return
    selection = manifest.get("character_selection")
    if not isinstance(selection, dict):
        selection = {}
        manifest["character_selection"] = selection
    world = blueprint.first("world")
    if world is None or "character_selection.mode" not in world.fields:
        selection["mode"] = "choose"
