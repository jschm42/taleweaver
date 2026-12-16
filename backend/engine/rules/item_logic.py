from typing import Optional

from backend.engine.rules.equipment_slots import canonical_slot, empty_equipment

# Keyword table for wearables, checked in order: the first slot with a matching
# keyword in the item name wins.
_WEARABLE_SLOT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Hands", ("gauntlets", "gloves", "mittens")),
    ("Arms", ("bracers", "bracer", "vambrace", "armguard", "bracelet", "wristband")),
    ("Back", ("cloak", "cape", "mantle", "backpack", "quiver")),
    ("Waist", ("belt", "sash", "girdle")),
    ("Head", ("helmet", "cap", "circlet", "crown", "hood", "hat", "mask", "head")),
    (
        "Chest",
        ("armor", "chest", "cuirass", "vest", "tunic", "robe", "shirt", "breastplate", "plate"),
    ),
    ("Legs", ("greaves", "leggings", "pants", "trousers", "breeches")),
    ("Feet", ("boots", "shoes", "sandals", "slippers", "footwear")),
    ("Ring_1", ("ring", "band", "signet")),
    ("Neck", ("amulet", "necklace", "pendant", "locket", "talisman")),
)

_OFFHAND_TOOL_KEYWORDS = ("shield", "buckler", "torch", "lantern")


def _wearable_slot(name_lower: str) -> Optional[str]:
    """Return the slot of a wearable whose name contains one of the slot keywords."""
    for slot, keywords in _WEARABLE_SLOT_KEYWORDS:
        if any(kw in name_lower for kw in keywords):
            return slot
    return None


def get_item_slot(name: str, item_type: str) -> Optional[str]:
    """
    Attempts to determine the appropriate equipment slot for an item based on its name and type.
    Returns None if the item is not equippable or no slot can be determined.
    """
    if not name or not item_type:
        return None

    type_upper = item_type.upper()
    name_lower = name.lower()

    # Weapons always go to MainHand by default
    if type_upper == "WEAPON":
        return "MainHand"
    if type_upper == "WEARABLE":
        return _wearable_slot(name_lower)
    # Tools might go to OffHand if they are held; pickaxes, hammers, etc. go to MainHand.
    if type_upper == "TOOL":
        if any(kw in name_lower for kw in _OFFHAND_TOOL_KEYWORDS):
            return "OffHand"
        return "MainHand"
    return None


def normalize_equipment_keys(equipment: Optional[dict]) -> dict:
    """Every standard slot under its canonical key (``ring_1`` -> ``Ring_1``); unknown keys drop."""
    normalized: dict = empty_equipment()
    for key, value in (equipment or {}).items():
        slot = key if key in normalized else canonical_slot(key)
        if slot and normalized.get(slot) is None:
            normalized[slot] = value
    return normalized
