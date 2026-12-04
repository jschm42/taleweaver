"""Adventure-level hero data: presets, the selection settings and the kit's tag extras.

* ``character_presets``: extra heroes next to the default hero (the template ``Avatar``).
* ``character_selection``: ``{mode, default_hero_id, known_tags, default_tags, default_teaser,
  allow_library, allow_portrait_redraw, stat_rules}``. ``mode`` ``fixed`` plays the default hero
  without asking, ``choose`` shows the selection; ``allow_library`` adds the player's own
  library characters there (clamped by ``stat_rules``, ``stat_rules.py``).
* ``starting_kit_extras``: ``[{tag, inventory: [item_id], equipment: {slot: item_id}}]``,
  added to the default kit (the template avatar's items) for heroes with that tag.
"""

from __future__ import annotations

import re
from typing import Any

from backend.engine.characters.sheet import (
    DEFAULT_HERO_ID,
    normalize_preset_id,
    normalize_sheet,
    normalize_tag,
    normalize_tags,
)
from backend.engine.characters.stat_rules import normalize_stat_rules
from backend.engine.party.equipment import normalize_slot

MAX_PRESETS = 8
MAX_KIT_EXTRAS = 20
MAX_KIT_ITEMS = 20
SELECTION_MODES = ("fixed", "choose")
_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


def normalize_presets(raw: Any) -> list[dict[str, Any]]:
    """Valid presets with unique ids, at most ``MAX_PRESETS``."""
    presets: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sheet in (normalize_sheet(entry) for entry in (raw if isinstance(raw, list) else [])):
        if not sheet or sheet["id"] in seen:
            continue
        seen.add(sheet["id"])
        presets.append(sheet)
    return presets[:MAX_PRESETS]


def normalize_selection(raw: Any, presets: list[dict[str, Any]]) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    mode = str(data.get("mode") or "fixed").strip().lower()
    preset_ids = {preset["id"] for preset in presets}
    default_id = normalize_preset_id(data.get("default_hero_id"))
    return {
        "mode": mode if mode in SELECTION_MODES else "fixed",
        "default_hero_id": default_id if default_id in preset_ids else DEFAULT_HERO_ID,
        "known_tags": normalize_tags(data.get("known_tags")),
        "default_tags": normalize_tags(data.get("default_tags")),
        "default_teaser": str(data.get("default_teaser") or "").strip()[:160],
        "allow_library": data.get("allow_library") is True,
        "allow_portrait_redraw": data.get("allow_portrait_redraw") is True,
        "stat_rules": normalize_stat_rules(data.get("stat_rules")),
    }


def _item_id(raw: Any) -> str | None:
    item_id = str(raw.get("id") if isinstance(raw, dict) else raw or "").strip()
    return item_id if _ITEM_ID_RE.match(item_id) else None


def _kit_inventory(raw: Any) -> list[str]:
    ids: list[str] = []
    for item_id in (_item_id(entry) for entry in (raw if isinstance(raw, list) else [])):
        if item_id and item_id not in ids:
            ids.append(item_id)
    return ids[:MAX_KIT_ITEMS]


def _kit_equipment(raw: Any) -> dict[str, str]:
    equipment: dict[str, str] = {}
    for slot_raw, item_raw in raw.items() if isinstance(raw, dict) else []:
        slot = normalize_slot(slot_raw) or normalize_slot(str(slot_raw).replace("_", ""))
        item_id = _item_id(item_raw)
        if slot and item_id:
            equipment[slot] = item_id
    return equipment


def normalize_kit_extras(raw: Any) -> list[dict[str, Any]]:
    """Tag extras with a valid tag and at least one item."""
    extras: list[dict[str, Any]] = []
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        tag = normalize_tag(entry.get("tag"))
        inventory = _kit_inventory(entry.get("inventory"))
        equipment = _kit_equipment(entry.get("equipment"))
        if tag and (inventory or equipment):
            extras.append({"tag": tag, "inventory": inventory, "equipment": equipment})
    return extras[:MAX_KIT_EXTRAS]


def hero_data(adventure: Any) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """The adventure's normalized ``(presets, selection, kit_extras)``."""
    presets = normalize_presets(getattr(adventure, "character_presets", None))
    selection = normalize_selection(getattr(adventure, "character_selection", None), presets)
    extras = normalize_kit_extras(getattr(adventure, "starting_kit_extras", None))
    return presets, selection, extras


def find_preset(presets: list[dict[str, Any]], hero_id: Any) -> dict[str, Any] | None:
    wanted = str(hero_id or "").strip().upper()
    return next((preset for preset in presets if preset["id"] == wanted), None)
