"""Turns an adventure of the old hero model into its characters.

Before the character roster, an adventure had a template protagonist (an ``Avatar`` row and the
manifest's ``protagonist`` block, the default hero ``HERO``) with the starting kit, item-free
hero presets that shared that kit, and ``starting_kit_extras`` (items for heroes with a tag).
``upgrade_legacy_roster`` is the one conversion, used by the migration, ``roster.load_roster``
for adventures not migrated yet, the importer and the manifest applier:

* the protagonist becomes character ``HERO`` (tags and teaser from ``default_tags`` /
  ``default_teaser``);
* a preset without items of its own gets a copy of the protagonist's kit;
* every kit extra is added to each character with its tag (inventory appended, equipment only
  into a free slot);
* the selection is marked ``roster_version`` 2.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from backend.engine.characters.character import (
    TRIGGER_LIMITS,
    character_item_ids,
    has_items,
    kit_equipment,
    kit_inventory,
    normalize_character,
)
from backend.engine.characters.presets import (
    MAX_PRESETS,
    ROSTER_VERSION,
    normalize_selection,
)
from backend.engine.characters.sheet import (
    ATTRIBUTES,
    DEFAULT_HERO_ID,
    normalize_tag,
    normalize_tags,
)

# What an old-model adventure without avatar row and manifest protagonist played: the same
# stand-in the old session start built, so such an adventure stays a one-character adventure.
LEGACY_DEFAULT_PROTAGONIST: dict[str, Any] = {"name": "You", "hp": 200, "stamina": 200, "mana": 200}

_PROFILE_KEYS = (
    "name", "role", "description", "goal", "character", "appearance", "voice", "profile_image", "exp",
)  # fmt: skip


def _pick(prot: dict[str, Any], stats: dict[str, Any], key: str) -> Any:
    value = prot.get(key)
    return value if value not in (None, "", []) else stats.get(key)


def protagonist_to_character(prot: dict[str, Any]) -> dict[str, Any]:
    """A raw character dict from a manifest ``protagonist`` block or an avatar's values.

    Generated manifests keep talents, actions and triggers at the top level, exported ones and
    avatars inside ``stats``; vitals are the maximum values.
    """
    raw_stats = prot.get("stats")
    stats: dict[str, Any] = raw_stats if isinstance(raw_stats, dict) else {}
    raw: dict[str, Any] = {key: prot.get(key) for key in _PROFILE_KEYS}
    raw["name"] = raw["name"] or "Hero"
    raw.update({key: prot.get(key) for key in ATTRIBUTES})
    for vital in ("hp", "stamina", "mana"):
        raw[vital] = prot.get(f"max_{vital}") or prot.get(vital)
    for key in ("talents", "special_actions", "tags", *TRIGGER_LIMITS):
        raw[key] = _pick(prot, stats, key)
    raw["starting_inventory"] = prot.get("starting_inventory") or prot.get("inventory")
    raw["starting_equipment"] = prot.get("starting_equipment") or prot.get("equipment")
    return raw


def avatar_values(avatar: Any) -> dict[str, Any]:
    """The values of a template ``Avatar`` row in the shape of a manifest protagonist."""
    keys = (*_PROFILE_KEYS, *ATTRIBUTES, "hp", "stamina", "mana", "max_hp", "max_stamina")
    values = {key: getattr(avatar, key, None) for key in (*keys, "max_mana")}
    values["stats"] = deepcopy(getattr(avatar, "stats", None) or {})
    values["inventory"] = deepcopy(getattr(avatar, "inventory", None) or [])
    values["equipment"] = deepcopy(getattr(avatar, "equipment", None) or {})
    return values


def _legacy_extras(raw: Any) -> list[dict[str, Any]]:
    extras = []
    for entry in raw if isinstance(raw, list) else []:
        tag = normalize_tag(entry.get("tag")) if isinstance(entry, dict) else None
        if tag:
            extras.append(
                {
                    "tag": tag,
                    "inventory": kit_inventory(entry.get("inventory")),
                    "equipment": kit_equipment(entry.get("equipment")),
                }
            )
    return extras


def _add_extra(character: dict[str, Any], extra: dict[str, Any]) -> None:
    held = character_item_ids(character)
    inventory = character["starting_inventory"]
    inventory.extend(item for item in extra["inventory"] if item not in held)
    equipment = character["starting_equipment"]
    for slot, item_id in extra["equipment"].items():
        if slot not in equipment and item_id not in held:
            equipment[slot] = item_id


def _hero(protagonist: Optional[dict[str, Any]], selection: dict[str, Any]) -> Optional[dict]:
    if not isinstance(protagonist, dict) or not protagonist:
        return None
    raw = protagonist_to_character(protagonist)
    raw["tags"] = normalize_tags(raw.get("tags")) or normalize_tags(selection.get("default_tags"))
    raw["teaser"] = protagonist.get("teaser") or selection.get("default_teaser")
    return normalize_character(raw, DEFAULT_HERO_ID)


def upgrade_legacy_roster(
    protagonist: Optional[dict[str, Any]],
    presets: Any,
    selection: Any,
    kit_extras: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """``(characters, selection)`` of an old-model adventure, marked as a roster."""
    old_selection = dict(selection) if isinstance(selection, dict) else {}
    hero = _hero(protagonist, old_selection)
    characters = [hero] if hero else []
    for entry in presets if isinstance(presets, list) else []:
        character = normalize_character(entry)
        if not character or any(c["id"] == character["id"] for c in characters):
            continue
        if hero and not has_items(character):
            character["starting_inventory"] = list(hero["starting_inventory"])
            character["starting_equipment"] = dict(hero["starting_equipment"])
        characters.append(character)
    for extra in _legacy_extras(kit_extras):
        for character in (c for c in characters if extra["tag"] in c["tags"]):
            _add_extra(character, extra)
    characters = characters[:MAX_PRESETS]
    old_selection["roster_version"] = ROSTER_VERSION
    return characters, normalize_selection(old_selection, characters)
