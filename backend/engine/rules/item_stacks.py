"""Item stacks: one item that stands for a quantity (coins, arrows, potions).

Configured in ``metadata_json["stack"]`` as ``{"quantity": int, "max": int, "places": [...]}``:
how much lies where the item itself starts, the most the protagonist can carry (0 = no limit)
and further places that hold some of it (``{"at": scene / container / NPC id, "quantity", "hidden"}``).

In a session every pile is an entity of its own. All piles of an item share its **base ID**
(``entity_states[pile]["cloned_from"]``). What the protagonist carries is always a single pile
under the base ID itself (``interaction/item_stack_flow.py`` sees to that), so scripts, rules
and guards address "the coins" by one ID. The live quantity is session state in
``entity_states[pile]["quantity"]``; the template row stays unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

ITEM_STACK_KEY = "stack"
QUANTITY_KEY = "quantity"
# entity_states key: the quantities the protagonist had when the stack triggers last ran.
STACK_LEDGER_KEY = "__stacks__"
MAX_STACK_QUANTITY = 999_999
MAX_STACK_PLACES = 60
STACK_HOOKS = ("on_stack_added", "on_stack_removed", "on_stack_empty")
STACK_HOOK_FIELDS = tuple(f"{hook}_{kind}" for hook in STACK_HOOKS for kind in ("script", "text"))
# Equipment, containers, switches and recipes are single things with a state of their own.
UNSTACKABLE_TYPES = frozenset(
    {
        "CONSTRUCTABLE",
        "CONTAINER",
        "CONTAINER_SWITCH",
        "STATIC",
        "SWITCH",
        "TIME_SKIP",
        "WEAPON",
        "WEARABLE",
    }
)

_AMOUNT_SUFFIX = re.compile(r"^(?P<ref>.*\S)\s*\*\s*(?P<amount>\d{1,6})$")
_AMOUNT_PREFIX = re.compile(r"^(?P<amount>\d{1,6})\s*[x×]?\s+(?P<ref>\S.*)$", re.I)


def as_quantity(raw: Any, default: int = 0) -> int:
    """``raw`` as a quantity within ``0..MAX_STACK_QUANTITY``."""
    if isinstance(raw, bool) or raw is None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(0, min(value, MAX_STACK_QUANTITY))


def normalize_places(raw: Any) -> list[dict[str, Any]]:
    """Valid ``{at, quantity, hidden}`` entries; a place named twice counts once."""
    places: dict[str, dict[str, Any]] = {}
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, Mapping):
            continue
        at = str(entry.get("at") or "").strip()[:50]
        quantity = as_quantity(entry.get(QUANTITY_KEY), 1)
        if not at or quantity < 1:
            continue
        place = {"at": at, QUANTITY_KEY: quantity, "hidden": entry.get("hidden") is True}
        places.setdefault(at.upper(), place)
    return list(places.values())[:MAX_STACK_PLACES]


def normalize_item_stack(raw: Any) -> dict[str, Any] | None:
    """Stored form of a stack block, or ``None`` when the item is a single thing."""
    if not raw or not isinstance(raw, Mapping):
        return None
    limit = as_quantity(raw.get("max"))
    quantity = max(1, as_quantity(raw.get(QUANTITY_KEY), 1))
    if limit:
        quantity = min(quantity, limit)
    return {
        QUANTITY_KEY: quantity,
        "max": limit,
        "places": normalize_places(raw.get("places")),
    }


def can_stack(item_type: Any) -> bool:
    return str(item_type or "").strip().upper() not in UNSTACKABLE_TYPES


def _field(item: Any, name: str) -> Any:
    return item.get(name) if isinstance(item, Mapping) else getattr(item, name, None)


def item_stack_of(item: Any) -> dict[str, Any] | None:
    """The normalized stack block of a ``WorldEntity``, item dict or manifest object."""
    if not item or not can_stack(_field(item, "item_type")):
        return None
    metadata = _field(item, "metadata_json")
    if isinstance(metadata, Mapping) and ITEM_STACK_KEY in metadata:
        return normalize_item_stack(metadata.get(ITEM_STACK_KEY))
    if isinstance(item, Mapping):
        return normalize_item_stack(item.get(ITEM_STACK_KEY))
    return None


def has_item_stack(item: Any) -> bool:
    return item_stack_of(item) is not None


def store_item_stack(metadata: dict[str, Any], raw: Any, item_type: Any = "") -> None:
    """Writes ``metadata["stack"]``, or removes it and its triggers for single items."""
    stack = normalize_item_stack(raw) if can_stack(item_type) else None
    if stack is not None:
        metadata[ITEM_STACK_KEY] = stack
        return
    metadata.pop(ITEM_STACK_KEY, None)
    for field in STACK_HOOK_FIELDS:
        metadata.pop(field, None)


def _override(item_id: str, entity_states: Any) -> Mapping[str, Any]:
    if not isinstance(entity_states, Mapping):
        return {}
    entry = entity_states.get(item_id)
    return entry if isinstance(entry, Mapping) else {}


def stack_quantity(item: Any, entity_states: Any = None) -> int:
    """Live quantity of one pile; a single item counts as 1."""
    stack = item_stack_of(item)
    if stack is None:
        return 1
    override = _override(str(_field(item, "id") or ""), entity_states)
    if QUANTITY_KEY in override:
        return as_quantity(override[QUANTITY_KEY])
    if isinstance(item, Mapping) and item.get(QUANTITY_KEY) is not None:
        return as_quantity(item[QUANTITY_KEY])
    return int(stack[QUANTITY_KEY])


def stack_base_id(item: Any, entity_states: Any = None) -> str:
    """Upper-case ID of the item a pile belongs to: its original, or the item itself."""
    own_id = str(_field(item, "id") or "").strip()
    origin = _override(own_id, entity_states).get("cloned_from")
    if not origin and isinstance(item, Mapping):
        origin = item.get("cloned_from")
    return str(origin or own_id).strip().upper()


def stack_view(item: Any, entity_states: Any = None) -> dict[str, Any] | None:
    """What the client shows: ``{quantity, max, base_id}``, or ``None`` for single items."""
    stack = item_stack_of(item)
    if stack is None:
        return None
    return {
        QUANTITY_KEY: stack_quantity(item, entity_states),
        "max": int(stack["max"]),
        "base_id": stack_base_id(item, entity_states),
    }


def with_live_quantity(entry: Any, entity_states: Any) -> Any:
    """An inventory entry of a pile with the quantity it holds now; others unchanged."""
    if not isinstance(entry, dict) or not has_item_stack(entry):
        return entry
    return {**entry, QUANTITY_KEY: stack_quantity(entry, entity_states)}


def carried_stack(inventory: Any, base_id: str, entity_states: Any) -> tuple[int, str]:
    """``(quantity, name)`` of a stack item in an inventory; ``(0, "")`` without it."""
    wanted = base_id.strip().upper()
    piles = [
        entry
        for entry in inventory or []
        if has_item_stack(entry) and stack_base_id(entry, entity_states) == wanted
    ]
    name = str(piles[0].get("name") or "") if piles else ""
    return sum(stack_quantity(pile, entity_states) for pile in piles), name


def split_amount(ref: str) -> tuple[str, int | None]:
    """``"ARROWS*5"`` or ``"5 arrows"`` -> ``("ARROWS", 5)``; without a number the amount is None."""
    text = str(ref or "").strip()
    match = _AMOUNT_SUFFIX.match(text) or _AMOUNT_PREFIX.match(text)
    if match is None:
        return text, None
    return match["ref"].strip(), int(match["amount"])


def quantity_label(name: str, quantity: int) -> str:
    """``"5x Arrow"``; the plain name for one."""
    return f"{quantity}x {name}" if quantity != 1 else name
