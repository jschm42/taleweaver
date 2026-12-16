"""The equipment slots of protagonists and companions, and the slot names items may use.

Items name the slots they fit in ``wearable_slots``. Older adventures, the item editor and
generated worlds used other names for some of them (``Finger``, ``Wrist``, ``Ring``, ...);
``slot_candidates`` maps every known name to the canonical slots, so such items still equip.
"""

from typing import Any, Optional

EQUIPMENT_SLOTS: tuple[str, ...] = (
    "Head",
    "Neck",
    "Chest",
    "Back",
    "Arms",
    "Hands",
    "Waist",
    "Legs",
    "Feet",
    "Ring_1",
    "Ring_2",
    "MainHand",
    "OffHand",
)

RING_SLOTS: tuple[str, ...] = ("Ring_1", "Ring_2")

# Lower-case alias -> the canonical slots it stands for (first free one is used).
_ALIASES: dict[str, tuple[str, ...]] = {
    "ring": RING_SLOTS,
    "rings": RING_SLOTS,
    "finger": RING_SLOTS,
    "fingers": RING_SLOTS,
    "ring1": ("Ring_1",),
    "ring2": ("Ring_2",),
    "wrist": ("Arms",),
    "wrists": ("Arms",),
    "arm": ("Arms",),
    "hand": ("Hands",),
    "belt": ("Waist",),
    "cloak": ("Back",),
    "mainhand": ("MainHand",),
    "main_hand": ("MainHand",),
    "weapon": ("MainHand",),
    "offhand": ("OffHand",),
    "off_hand": ("OffHand",),
    "shield": ("OffHand",),
    "amulet": ("Neck",),
}

_BY_LOWER = {slot.lower(): slot for slot in EQUIPMENT_SLOTS}


def slot_candidates(raw: Any) -> tuple[str, ...]:
    """The canonical slots a slot name stands for; empty for unknown names."""
    text = str(raw or "").strip().lower()
    if not text:
        return ()
    if text in _BY_LOWER:
        return (_BY_LOWER[text],)
    return _ALIASES.get(text) or _ALIASES.get(text.replace(" ", ""), ())


def canonical_slot(raw: Any) -> Optional[str]:
    """The canonical slot of a slot name (``Finger`` -> ``Ring_1``), or None when unknown."""
    candidates = slot_candidates(raw)
    return candidates[0] if candidates else None


def item_slot_candidates(wearable_slots: Any) -> list[str]:
    """All canonical slots an item's ``wearable_slots`` (list or single name) allow, in order."""
    values = wearable_slots if isinstance(wearable_slots, list) else [wearable_slots]
    result: list[str] = []
    for value in values:
        result.extend(slot for slot in slot_candidates(value) if slot not in result)
    return result


def empty_equipment() -> dict[str, None]:
    """A fresh equipment map with every slot empty."""
    return dict.fromkeys(EQUIPMENT_SLOTS)
