"""Stores the manifest's characters (the roster) and resolves their portraits.

A manifest names its characters either as a roster (``character_presets`` with
``character_selection.roster_version`` 2, written by the exporter) or in the old shape: a
``protagonist`` block, item-free presets and ``starting_kit_extras`` (the World-Builder and
older files). The old shape goes through ``legacy_roster.upgrade_legacy_roster``. A manifest
without any character keys keeps the stored roster.

Every character's starting items are held in the ``INVENTORY`` location; the session start
hands them to the chosen hero (``hero_kit.kit_overrides``).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional

from backend.engine.characters.hero_kit import roster_item_ids
from backend.engine.characters.legacy_roster import upgrade_legacy_roster
from backend.engine.characters.presets import (
    hero_data,
    is_roster,
    normalize_presets,
    normalize_selection,
)
from backend.engine.characters.sheet import DEFAULT_HERO_ID
from backend.engine.characters.storage import store_roster
from backend.engine.manifest_apply.adventure_meta import adventure_field
from backend.engine.manifest_apply.avatar import (
    StartingItems,
    collect_starting_items,
    resolve_portrait,
    stored_voice,
)
from backend.engine.manifest_apply.context import ApplyContext
from backend.engine.media.image_prompt_context import clean_appearance

Roster = tuple[list[dict[str, Any]], dict[str, Any]]


def _raw_characters(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    prot = manifest.get("protagonist")
    presets = adventure_field(manifest, "character_presets") or []
    raw = [prot] if isinstance(prot, dict) and prot else []
    return raw + [entry for entry in presets if isinstance(entry, dict)]


def incoming_roster(manifest: dict[str, Any]) -> Optional[Roster]:
    """The manifest's characters, or ``None`` when it names none."""
    presets = adventure_field(manifest, "character_presets")
    selection = adventure_field(manifest, "character_selection")
    if is_roster(selection):
        characters = normalize_presets(presets)
        return characters, normalize_selection(selection, characters)
    protagonist = manifest.get("protagonist")
    if not protagonist and presets is None:
        return None
    return upgrade_legacy_roster(
        protagonist if isinstance(protagonist, dict) else None,
        presets,
        selection,
        adventure_field(manifest, "starting_kit_extras"),
    )


def inline_item_definitions(manifest: dict[str, Any]) -> StartingItems:
    """Item definitions written inline in the characters' starting items."""
    items = StartingItems()
    for raw in _raw_characters(manifest):
        found = collect_starting_items(raw)
        items.item_defs.update(found.item_defs)
    return items


def _legacy_source(manifest: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]:
    """Portrait hints: the legacy protagonist block for ``HERO``, else the character itself."""
    prot = manifest.get("protagonist")
    legacy = not is_roster(adventure_field(manifest, "character_selection"))
    if legacy and character["id"] == DEFAULT_HERO_ID and isinstance(prot, dict):
        return {"source_asset_id": prot.get("source_asset_id"), **character}
    return character


def _image_key(manifest: dict[str, Any], char_id: str) -> str:
    """Key into ``existing_images``: an older file's protagonist portrait is ``PROTAGONIST``.

    A roster file's ``protagonist`` block only mirrors the preselected character, so roster
    characters use their own key (prefixed, so it never matches an entity image).
    """
    legacy = not is_roster(adventure_field(manifest, "character_selection"))
    if legacy and char_id == DEFAULT_HERO_ID:
        return "PROTAGONIST"
    return f"CHARACTER_{char_id}"


async def _with_portrait(
    ctx: ApplyContext, manifest: dict[str, Any], character: dict[str, Any], stored: Optional[str]
) -> None:
    character["appearance"] = clean_appearance(character.get("appearance")) or ""
    character["voice"] = stored_voice(character.get("voice")) or ""
    source = _legacy_source(manifest, character)
    image_key = _image_key(manifest, character["id"])
    view = SimpleNamespace(**{**character, "profile_image": stored})
    character["profile_image"] = await resolve_portrait(ctx, view, source, image_key)


async def persist_roster(ctx: ApplyContext) -> set[str]:
    """Stores the manifest's characters; returns the item ids they start with."""
    adventure = ctx.adventure
    roster = incoming_roster(ctx.manifest)
    if adventure is None:
        return set()
    if roster is None:
        return roster_item_ids(*hero_data(adventure))
    characters, selection = roster
    stored = {c["id"]: c["profile_image"] for c in hero_data(adventure)[0]}
    for character in characters:
        await _with_portrait(ctx, ctx.manifest, character, stored.get(character["id"]))
    store_roster(adventure, characters, selection)
    return roster_item_ids(*hero_data(adventure))
