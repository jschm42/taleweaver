"""Selectable heroes in the blueprint merge: ``[Hero]`` characters and the hero choice.

``[Hero]`` blocks (every ``[Protagonist]`` after the first) go to ``character_presets`` like other
collections; this module supplies the entry for a hero the LLM dropped. The protagonist keeps
its ``tags`` and ``teaser`` (it becomes character ``HERO``).
"""

from __future__ import annotations

from typing import Any

from backend.engine.blueprint.models import Blueprint, BlueprintBlock


def default_hero(block: BlueprintBlock) -> dict[str, Any]:
    """A preset entry for a ``[Hero]`` the generated world lacks."""
    return {
        "id": block.ref,
        "name": block.name or block.ref.replace("_", " ").title(),
        "description": block.description,
    }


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
