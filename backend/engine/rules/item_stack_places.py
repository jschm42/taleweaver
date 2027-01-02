"""The further places of item stacks, seen from the scene, container or NPC that holds them.

They are stored on the item (``metadata_json["stack"]["places"]``, ``rules/item_stacks.py``), so a
renamed or deleted holder has to be followed there.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.engine.rules.item_stacks import ITEM_STACK_KEY, normalize_item_stack

Place = dict[str, Any]


def with_stored_places(raw: Any, stored: Any) -> Any:
    """New stack settings without ``places`` keep the stored ones; ``[]`` removes them."""
    if not raw or not isinstance(raw, dict) or "places" in raw or not isinstance(stored, dict):
        return raw
    return {**raw, "places": stored.get("places")}


def _map_places(item: Any, change: Callable[[Place], Place | None]) -> None:
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    stack = normalize_item_stack(metadata.get(ITEM_STACK_KEY))
    if stack is None:
        return
    places = [place for place in map(change, stack["places"]) if place is not None]
    if places != stack["places"]:
        item.metadata_json = {**metadata, ITEM_STACK_KEY: {**stack, "places": places}}


def rename_stack_place(item: Any, old_id: str, new_id: str) -> None:
    """Repoints the item's place ``old_id`` after the scene, container or NPC got a new ID."""
    old_key = old_id.upper()
    _map_places(item, lambda p: {**p, "at": new_id} if p["at"].upper() == old_key else p)


def remove_stack_places(item: Any, holder_ids: set[str]) -> None:
    """Drops the places of holders (upper-case IDs) that no longer exist."""
    _map_places(item, lambda p: None if p["at"].upper() in holder_ids else p)
