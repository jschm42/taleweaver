"""Item tags: normalized free-form labels stored in ``metadata_json["tags"]``.

Reuses the hero tag rules (``backend.engine.characters.sheet``): lower-case, unique,
spaces turned into hyphens, 1-32 characters matching ``[a-z0-9_-]``, capped at 12 tags.
Tags are available on every item type (including ``CONSTRUCTABLE``) for scripts,
editor filtering, and upcoming shops (#199). They are never sent to LLM prompts by
default so they add zero token cost.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.engine.characters.sheet import MAX_TAGS, normalize_tag, normalize_tags

ITEM_TAGS_KEY = "tags"
MAX_ITEM_TAGS = MAX_TAGS


def normalize_item_tag(raw: Any) -> str | None:
    """Returns a normalized lower-case item tag, or ``None`` when invalid."""
    return normalize_tag(raw)


def normalize_item_tags(raw: Any) -> list[str]:
    """Normalizes a list or comma-separated string into unique lower-case item tags."""
    return normalize_tags(raw)


def item_tags_of(entity_or_meta: Any) -> list[str]:
    """Returns normalized tags from a ``WorldEntity``, item dict, or metadata dict."""
    if not entity_or_meta:
        return []
    is_mapping = isinstance(entity_or_meta, Mapping)
    if is_mapping and ITEM_TAGS_KEY in entity_or_meta:
        raw_top = entity_or_meta.get(ITEM_TAGS_KEY)
        if raw_top:
            return normalize_item_tags(raw_top)
    metadata = (
        entity_or_meta.get("metadata_json")
        if is_mapping
        else getattr(entity_or_meta, "metadata_json", None)
    )
    if isinstance(metadata, Mapping):
        return normalize_item_tags(metadata.get(ITEM_TAGS_KEY))
    return []


def has_item_tag(entity_or_meta: Any, tag: Any) -> bool:
    """True when ``entity_or_meta`` carries ``tag`` (case- and space-normalized)."""
    wanted = normalize_item_tag(tag)
    if not wanted:
        return False
    return wanted in item_tags_of(entity_or_meta)


def store_item_tags(metadata: dict[str, Any], raw_tags: Any) -> list[str]:
    """Normalizes ``raw_tags`` into ``metadata["tags"]``, dropping the key when empty."""
    cleaned = normalize_item_tags(raw_tags)
    if cleaned:
        metadata[ITEM_TAGS_KEY] = cleaned
    else:
        metadata.pop(ITEM_TAGS_KEY, None)
    return cleaned
