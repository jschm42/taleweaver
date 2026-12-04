"""Converters for the selectable-hero keys of a blueprint (``[World]``, ``[Hero]``, ``[Kit]``).

Spec: ``docs/specs/selectable_protagonists.md``, section 10.
"""

from __future__ import annotations

import re
from typing import Any

from backend.engine.blueprint.converters import ident_list
from backend.engine.characters.sheet import normalize_tag, normalize_tags

_RANGE_RE = re.compile(r"^\s*(\d+)\s*(?:-|\.\.|to)\s*(\d+)\s*$")


def hero_tags(raw: str) -> list[str]:
    """``Thief, night owl`` -> ``["thief", "night-owl"]``."""
    tags = normalize_tags(raw)
    if not tags:
        raise ValueError(f"expected comma-separated tags, got '{raw.strip()}'")
    return tags


def stat_range(raw: str) -> list[int]:
    """``60-120`` -> ``[60, 120]`` (lowest, highest)."""
    match = _RANGE_RE.match(raw)
    if not match:
        raise ValueError(f"expected a range like '60-120', got '{raw.strip()}'")
    low, high = sorted((int(match.group(1)), int(match.group(2))))
    return [low, high]


def attribute_range(raw: str) -> dict[str, int]:
    """``3-18`` -> ``{"min": 3, "max": 18}``."""
    low, high = stat_range(raw)
    return {"min": low, "max": high}


def kit_extra(raw: str) -> dict[str, Any]:
    """``thief -> LOCKPICK, ROPE`` -> ``{"tag": "thief", "inventory": [...], "equipment": {}}``."""
    tag_raw, arrow, items_raw = raw.partition("->")
    tag = normalize_tag(tag_raw)
    items = ident_list(items_raw)
    if not arrow or not tag or not items:
        raise ValueError(f"expected 'tag -> ITEM_A, ITEM_B', got '{raw.strip()}'")
    return {"tag": tag, "inventory": items, "equipment": {}}
