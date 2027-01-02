"""Item resources: charges, ammunition, fuel, and durability (#307 Stage 1).

One optional resource per item (except ``CONSTRUCTABLE`` recipes), stored in
``metadata_json["resource"]`` as:
``{"label": str, "max": int, "current": int, "cost_per_use": int, "empty_message": str}``.

The live value is session state in ``state.entity_states[item_id]["resource_current"]``;
the template row stays unchanged.

Instead of a counter of its own the resource can name a stack item (``rules/item_stacks.py``):
``{"label", "item_id": "ARROWS", "cost_per_use", "empty_message"}``. Uses then take pieces off the
stack the protagonist carries; its quantity is the one and only count.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.engine.rules.item_stacks import carried_stack

ITEM_RESOURCE_KEY = "resource"
RESOURCE_CURRENT_STATE_KEY = "resource_current"
DEFAULT_RESOURCE_LABEL = "Charges"
LABEL_MAX_LEN = 32
EMPTY_MSG_MAX_LEN = 300
MAX_RESOURCE_CAP = 9999
LINKED_ITEM_KEY = "item_id"


def _as_int(raw: Any, default: int) -> int:
    if isinstance(raw, bool):
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _normalize_linked(raw: Mapping[str, Any], item_id: str) -> dict[str, Any]:
    """A resource that is a stack item; an empty label means the name of that item."""
    label = str(raw.get("label") or "").strip()[:LABEL_MAX_LEN]
    return {
        "label": "" if label == DEFAULT_RESOURCE_LABEL else label,
        LINKED_ITEM_KEY: item_id[:50],
        "cost_per_use": max(0, min(_as_int(raw.get("cost_per_use"), 1), MAX_RESOURCE_CAP)),
        "empty_message": str(raw.get("empty_message") or "").strip()[:EMPTY_MSG_MAX_LEN],
    }


def normalize_item_resource(raw: Any) -> dict[str, Any] | None:
    """Normalizes a resource dict; ``None`` when disabled (no stack item and ``max < 1``)."""
    if not isinstance(raw, Mapping):
        return None
    linked_id = str(raw.get(LINKED_ITEM_KEY) or "").strip()
    if linked_id:
        return _normalize_linked(raw, linked_id)
    max_val = _as_int(raw.get("max"), 0)
    if max_val < 1:
        return None
    max_clamped = min(max_val, MAX_RESOURCE_CAP)
    raw_current = raw.get("current")
    current = max_clamped if raw_current is None else _as_int(raw_current, max_clamped)
    current_clamped = max(0, min(current, max_clamped))
    raw_cost = raw.get("cost_per_use")
    cost = 1 if raw_cost is None else _as_int(raw_cost, 1)
    cost_clamped = max(0, min(cost, max_clamped))
    label = str(raw.get("label") or "").strip()[:LABEL_MAX_LEN] or DEFAULT_RESOURCE_LABEL
    empty_message = str(raw.get("empty_message") or "").strip()[:EMPTY_MSG_MAX_LEN]
    return {
        "label": label,
        "max": max_clamped,
        "current": current_clamped,
        "cost_per_use": cost_clamped,
        "empty_message": empty_message,
    }


def _is_constructable(entity_or_meta: Any) -> bool:
    is_mapping = isinstance(entity_or_meta, Mapping)
    raw_type = (
        entity_or_meta.get("item_type") if is_mapping else getattr(entity_or_meta, "item_type", "")
    )
    return str(raw_type or "").upper() == "CONSTRUCTABLE"


def item_resource_of(entity_or_meta: Any) -> dict[str, Any] | None:
    """Returns normalized resource config from a ``WorldEntity``, item dict, or metadata dict."""
    if not entity_or_meta or _is_constructable(entity_or_meta):
        return None
    is_mapping = isinstance(entity_or_meta, Mapping)
    if is_mapping and ITEM_RESOURCE_KEY in entity_or_meta:
        cfg = normalize_item_resource(entity_or_meta.get(ITEM_RESOURCE_KEY))
        if cfg is not None:
            return cfg
    metadata = (
        entity_or_meta.get("metadata_json")
        if is_mapping
        else getattr(entity_or_meta, "metadata_json", None)
    )
    if isinstance(metadata, Mapping) and ITEM_RESOURCE_KEY in metadata:
        return normalize_item_resource(metadata.get(ITEM_RESOURCE_KEY))
    return None


def has_item_resource(entity_or_meta: Any) -> bool:
    """True when the entity or metadata configures a valid item resource."""
    return item_resource_of(entity_or_meta) is not None


def linked_item_id(resource: Any) -> str:
    """ID of the stack item a resource (stored or view) spends, ``""`` for an own counter."""
    return str(resource.get(LINKED_ITEM_KEY) or "") if isinstance(resource, Mapping) else ""


def rename_linked_item(item: Any, old_id: str, new_id: str) -> None:
    """Repoints the item's resource after the stack item it spends got a new ID."""
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    resource = metadata.get(ITEM_RESOURCE_KEY)
    if isinstance(resource, dict) and linked_item_id(resource).upper() == old_id.upper():
        item.metadata_json = {
            **metadata,
            ITEM_RESOURCE_KEY: {**resource, LINKED_ITEM_KEY: new_id},
        }


def store_item_resource(
    metadata: dict[str, Any], raw: Any, item_type: str = ""
) -> dict[str, Any] | None:
    """Normalizes and writes ``metadata["resource"]`` (removes it for recipes or empty input)."""
    if str(item_type or "").upper() == "CONSTRUCTABLE":
        metadata.pop(ITEM_RESOURCE_KEY, None)
        return None
    normalized = normalize_item_resource(raw)
    if normalized is not None:
        metadata[ITEM_RESOURCE_KEY] = normalized
        return normalized
    metadata.pop(ITEM_RESOURCE_KEY, None)
    return None


def _item_id(item: Any) -> str:
    raw = item.get("id") if isinstance(item, Mapping) else getattr(item, "id", "")
    return str(raw or "").strip()


def _override_for(item: Any, entity_states: Any) -> Mapping[str, Any] | None:
    if not isinstance(entity_states, Mapping):
        return None
    item_id = _item_id(item)
    if not item_id:
        return None
    direct = entity_states.get(item_id)
    if isinstance(direct, Mapping):
        return direct
    upper = item_id.upper()
    for key, val in entity_states.items():
        if isinstance(val, Mapping) and str(key).strip().upper() == upper:
            return val
    return None


def effective_resource_current(item: Any, entity_states: Any = None) -> int | None:
    """Live current resource value using ``entity_states`` override, clamped to ``0..max``."""
    cfg = item_resource_of(item)
    if cfg is None or linked_item_id(cfg):
        return None
    raw_val: Any = None
    override = _override_for(item, entity_states)
    if override is not None and RESOURCE_CURRENT_STATE_KEY in override:
        raw_val = override.get(RESOURCE_CURRENT_STATE_KEY)
    elif isinstance(item, Mapping) and RESOURCE_CURRENT_STATE_KEY in item:
        raw_val = item.get(RESOURCE_CURRENT_STATE_KEY)
    if raw_val is None:
        return int(cfg["current"])
    return max(0, min(_as_int(raw_val, int(cfg["current"])), int(cfg["max"])))


def linked_resource_view(
    cfg: Mapping[str, Any], current: int, name: str = "", limit: int = 0
) -> dict[str, Any]:
    """Live view of a resource that is a stack item; ``max`` 0 means there is no capacity."""
    item_id = linked_item_id(cfg)
    return {
        "label": str(cfg["label"] or name or item_id.replace("_", " ").capitalize()),
        LINKED_ITEM_KEY: item_id,
        "current": current,
        "max": limit,
        "cost_per_use": int(cfg["cost_per_use"]),
        "empty_message": str(cfg["empty_message"]),
        "is_empty": current <= 0,
    }


def effective_resource_view(
    item: Any, entity_states: Any = None, inventory: Any = None
) -> dict[str, Any] | None:
    """Returns live ``{label, current, max, cost_per_use, empty_message, is_empty}`` or ``None``.

    ``inventory`` (what the item's owner carries) counts a resource that is a stack item.
    """
    cfg = item_resource_of(item)
    if cfg is None:
        return None
    if linked_item_id(cfg):
        quantity, name = carried_stack(inventory, linked_item_id(cfg), entity_states)
        return linked_resource_view(cfg, quantity, name)
    current = effective_resource_current(item, entity_states)
    if current is None:
        current = int(cfg["current"])
    return {
        "label": str(cfg["label"]),
        "current": current,
        "max": int(cfg["max"]),
        "cost_per_use": int(cfg["cost_per_use"]),
        "empty_message": str(cfg["empty_message"]),
        "is_empty": current <= 0,
    }


def format_resource_badge(view: Mapping[str, Any]) -> str:
    """Compact text, e.g. ``'3/5'``; just the quantity for a stack item."""
    return f"{view['current']}/{view['max']}" if view["max"] else str(view["current"])


def format_resource_prompt(view: Mapping[str, Any]) -> str:
    """Short prompt text, e.g. ``'Fuel 3/5'``."""
    return f"{view['label']} {format_resource_badge(view)}"


def empty_resource_message(item: Any, view: Mapping[str, Any], item_name: str = "") -> str:
    """Custom ``empty_message`` when configured, otherwise a readable default."""
    custom = str(view.get("empty_message") or "").strip()
    if custom:
        return custom
    raw_name = (
        item_name
        or (item.get("name") if isinstance(item, Mapping) else getattr(item, "name", ""))
        or _item_id(item)
        or "This item"
    )
    label = str(view.get("label") or DEFAULT_RESOURCE_LABEL).lower()
    return f"{raw_name} has no {label} left."
