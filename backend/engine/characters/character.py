"""Full character sheets of an adventure: the library sheet plus what the hero starts with.

On top of ``sheet.normalize_sheet`` a character carries its own starting items (item ids of the
adventure's objects), its EXP and the protagonist triggers (``on_hp_change_*``,
``on_status_change_*``). The same kit shape (``inventory`` ids, ``equipment`` slot -> id) is the
adventure's kit for players' own library characters (``character_selection.library_kit``).
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.engine.characters.sheet import int_in, normalize_sheet
from backend.engine.party.equipment import normalize_slot

MAX_KIT_ITEMS = 40
TRIGGER_LIMITS = {
    "on_hp_change_script": 20000,
    "on_hp_change_text": 2000,
    "on_status_change_script": 20000,
    "on_status_change_text": 2000,
}
_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_MAX_EXP = 10_000_000


def item_ref(raw: Any) -> Optional[str]:
    """The item id of an id or an item dict, if it is a valid id."""
    item_id = str(raw.get("id") if isinstance(raw, dict) else raw or "").strip()
    return item_id if _ITEM_ID_RE.match(item_id) else None


def kit_inventory(raw: Any) -> list[str]:
    ids: list[str] = []
    for item_id in (item_ref(entry) for entry in (raw if isinstance(raw, list) else [])):
        if item_id and item_id not in ids:
            ids.append(item_id)
    return ids[:MAX_KIT_ITEMS]


def kit_equipment(raw: Any) -> dict[str, str]:
    """Slot -> item id; slot names in their canonical form (``MainHand``, ``Ring_1``, ...)."""
    equipment: dict[str, str] = {}
    for slot_raw, item_raw in raw.items() if isinstance(raw, dict) else []:
        slot = normalize_slot(slot_raw) or normalize_slot(str(slot_raw).replace("_", ""))
        item_id = item_ref(item_raw)
        if slot and item_id:
            equipment[slot] = item_id
    return equipment


def normalize_kit(raw: Any) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    return {
        "inventory": kit_inventory(data.get("inventory")),
        "equipment": kit_equipment(data.get("equipment")),
    }


def kit_item_ids(holder: dict[str, Any], inventory_key: str, equipment_key: str) -> set[str]:
    """Every item id a character (or a kit) starts with."""
    ids = set(holder.get(inventory_key) or [])
    ids.update((holder.get(equipment_key) or {}).values())
    return {str(item_id) for item_id in ids if item_id}


def character_item_ids(character: dict[str, Any]) -> set[str]:
    return kit_item_ids(character, "starting_inventory", "starting_equipment")


def has_items(character: dict[str, Any]) -> bool:
    return bool(character_item_ids(character))


def normalize_character(raw: Any, char_id: Optional[str] = None) -> Optional[dict[str, Any]]:
    """A clean character sheet, or ``None`` without a valid id or name."""
    sheet = normalize_sheet(raw, char_id)
    if sheet is None:
        return None
    sheet["exp"] = int_in(raw.get("exp"), 0, 0, _MAX_EXP)
    sheet["starting_inventory"] = kit_inventory(raw.get("starting_inventory"))
    sheet["starting_equipment"] = kit_equipment(raw.get("starting_equipment"))
    for key, limit in TRIGGER_LIMITS.items():
        sheet[key] = str(raw.get(key) or "").strip()[:limit]
    return sheet
