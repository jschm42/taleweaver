"""Selectable-hero checks (see docs/specs/selectable_protagonists.md).

Kit extras must name existing items, and in ``choose`` mode the author texts should say
``{hero}`` instead of one hero's literal name, which would read wrong for the others.
"""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import ValidationContext, finding
from backend.engine.characters.presets import hero_data
from backend.schemas.validation import ValidationFinding

_TEXT_FIELDS = ("plot", "rules", "intro_text", "completed_condition", "gameover_condition")


class _AdventureView:
    """Attribute view of the payload's adventure dict for ``hero_data``."""

    def __init__(self, adventure: dict[str, Any]) -> None:
        self.character_presets = adventure.get("character_presets")
        self.character_selection = adventure.get("character_selection")
        self.starting_kit_extras = adventure.get("starting_kit_extras")


def _kit_item_ids(extra: dict[str, Any]) -> list[str]:
    return [*extra.get("inventory", []), *extra.get("equipment", {}).values()]


def check_kit_extra_items(ctx: ValidationContext) -> list[ValidationFinding]:
    _, _, extras = hero_data(_AdventureView(ctx.adventure))
    return [
        finding(
            "error",
            "kit_extra_item_missing",
            f"The starting-kit extra for tag '{extra['tag']}' names item '{item_id}', "
            "which does not exist.",
            location="adventure:starting_kit_extras",
            item_id=item_id,
        )
        for extra in extras
        for item_id in _kit_item_ids(extra)
        if item_id not in ctx.object_ids
    ]


def _hero_names(ctx: ValidationContext, presets: list[dict[str, Any]]) -> list[str]:
    names = [str(ctx.protagonist.get("name") or ""), *(str(p.get("name") or "") for p in presets)]
    return [name for name in names if len(name.strip()) >= 3]


def check_literal_hero_names(ctx: ValidationContext) -> list[ValidationFinding]:
    presets, selection, _ = hero_data(_AdventureView(ctx.adventure))
    if selection["mode"] != "choose" or not presets:
        return []
    names = _hero_names(ctx, presets)
    hits = [
        (field, name)
        for field in _TEXT_FIELDS
        for name in names
        if name in str(ctx.adventure.get(field) or "")
    ]
    return [
        finding(
            "warn",
            "literal_hero_name",
            f"The adventure's {field} names the hero '{name}'; the player may pick "
            "another hero. Write {hero} instead.",
            location=f"adventure:{field}",
            hero_name=name,
        )
        for field, name in hits
    ]
