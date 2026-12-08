"""Which entities sit inside containers (inventory refs of CONTAINER / CONTAINER_SWITCH items)."""

from __future__ import annotations

from typing import Any

CONTAINER_TYPES = frozenset({"CONTAINER", "CONTAINER_SWITCH"})


def inventory_entity_ids(inventory: Any) -> set[str]:
    """Entity IDs of a mixed inventory payload (string IDs or dict items)."""
    if not isinstance(inventory, list):
        return set()
    item_ids: set[str] = set()
    for entry in inventory:
        raw_id = entry.get("id") if isinstance(entry, dict) else entry
        if isinstance(raw_id, str) and raw_id.strip():
            item_ids.add(raw_id.strip())
    return item_ids


def contained_item_ids(entities: list[dict[str, Any]]) -> set[str]:
    """IDs of the entities stored inside the container objects among ``entities``."""
    contained: set[str] = set()
    for entity in entities:
        if str(entity.get("item_type") or "").upper() not in CONTAINER_TYPES:
            continue
        contained.update(inventory_entity_ids(entity.get("inventory")))
    return contained
