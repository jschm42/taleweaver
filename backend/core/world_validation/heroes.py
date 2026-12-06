"""Character checks (see docs/specs/selectable_protagonists.md).

An adventure needs at least one character to be started. A roster payload's characters must
start with existing items; an older payload (a ``protagonist`` block plus item-free presets and
``starting_kit_extras``, e.g. a freshly generated manifest) is checked through its protagonist
(``entities.check_protagonist_items``) and its kit extras. In ``choose`` mode the author texts
should say ``{hero}`` instead of one hero's literal name, which would read wrong for the others.
An adventure played with own characters only (``hero_sources`` ``library``) needs no character of
its own, and only the library kit counts as a starting kit there.
"""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import ValidationContext, finding
from backend.engine.characters.character import character_item_ids, kit_item_ids
from backend.engine.characters.legacy_roster import upgrade_legacy_roster
from backend.engine.characters.presets import (
    is_roster,
    normalize_presets,
    normalize_selection,
    offers_prepared,
)
from backend.schemas.validation import ValidationFinding

_TEXT_FIELDS = ("plot", "rules", "intro_text", "completed_condition", "gameover_condition")


def is_roster_payload(ctx: ValidationContext) -> bool:
    return is_roster(ctx.adventure.get("character_selection"))


def payload_characters(
    adventure: dict[str, Any], protagonist: Any
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """A validation payload's characters and selection, an older payload converted."""
    if is_roster(adventure.get("character_selection")):
        characters = normalize_presets(adventure.get("character_presets"))
        return characters, normalize_selection(adventure.get("character_selection"), characters)
    return upgrade_legacy_roster(
        protagonist if isinstance(protagonist, dict) and protagonist else None,
        adventure.get("character_presets"),
        adventure.get("character_selection"),
        adventure.get("starting_kit_extras"),
    )


def payload_roster(ctx: ValidationContext) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return payload_characters(ctx.adventure, ctx.protagonist)


def common_starting_items(ctx: ValidationContext) -> set[str]:
    """Items every playable character starts with (the library kit counts when allowed)."""
    characters, selection = payload_roster(ctx)
    kits = [character_item_ids(c) for c in characters] if offers_prepared(selection) else []
    if selection.get("allow_library"):
        kits.append(kit_item_ids(selection.get("library_kit") or {}, "inventory", "equipment"))
    return set.intersection(*kits) if kits else set()


def check_has_characters(ctx: ValidationContext) -> list[ValidationFinding]:
    """Only a roster payload can lack characters: an older one without a protagonist keeps the
    stored characters (generated manifests) or plays a stand-in (old adventures)."""
    if not is_roster_payload(ctx):
        return []
    characters, selection = payload_roster(ctx)
    if characters or not offers_prepared(selection):
        return []
    return [
        finding(
            "error",
            "no_characters",
            "The adventure has no playable character, so it cannot be started. "
            "Add one on the Protagonist page.",
            location="adventure:character_presets",
        )
    ]


def _missing_character_items(
    ctx: ValidationContext, character: dict[str, Any]
) -> list[ValidationFinding]:
    return [
        finding(
            "error",
            "character_item_missing",
            f"Character '{character['name']}' starts with item '{item_id}', which does not exist.",
            location=f"character:{character['id']}",
            character_id=character["id"],
            missing_ref=item_id,
        )
        for item_id in sorted(character_item_ids(character))
        if item_id not in ctx.object_ids
    ]


def check_character_items(ctx: ValidationContext) -> list[ValidationFinding]:
    if not is_roster_payload(ctx):
        return []
    characters, selection = payload_roster(ctx)
    findings = [f for c in characters for f in _missing_character_items(ctx, c)]
    library_kit = {"id": "library_kit", "name": "Library kit", **_kit(selection)}
    return findings + _missing_character_items(ctx, library_kit)


def _kit(selection: dict[str, Any]) -> dict[str, Any]:
    kit = selection.get("library_kit") or {}
    return {
        "starting_inventory": list(kit.get("inventory") or []),
        "starting_equipment": dict(kit.get("equipment") or {}),
    }


def _extra_item_ids(extra: Any) -> list[str]:
    if not isinstance(extra, dict):
        return []
    equipment = extra.get("equipment") if isinstance(extra.get("equipment"), dict) else {}
    entries = [*(extra.get("inventory") or []), *equipment.values()]
    return [str(e) for e in entries if isinstance(e, str) and e]


def check_kit_extra_items(ctx: ValidationContext) -> list[ValidationFinding]:
    """An older payload's ``starting_kit_extras`` must name existing items."""
    if is_roster_payload(ctx):
        return []
    extras = ctx.adventure.get("starting_kit_extras") or []
    return [
        finding(
            "error",
            "kit_extra_item_missing",
            f"The starting-kit extra for tag '{extra.get('tag')}' names item '{item_id}', "
            "which does not exist.",
            location="adventure:starting_kit_extras",
            item_id=item_id,
        )
        for extra in extras
        for item_id in _extra_item_ids(extra)
        if item_id not in ctx.object_ids
    ]


def check_literal_hero_names(ctx: ValidationContext) -> list[ValidationFinding]:
    characters, selection = payload_roster(ctx)
    several = selection["mode"] == "choose" and len(characters) > 1
    if not several and not selection.get("allow_library"):
        return []
    names = [c["name"] for c in characters if len(c["name"].strip()) >= 3]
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
            f"The adventure's {field} names the hero '{name}'; the player may play "
            "another hero. Write {hero} instead.",
            location=f"adventure:{field}",
            hero_name=name,
        )
        for field, name in hits
    ]
