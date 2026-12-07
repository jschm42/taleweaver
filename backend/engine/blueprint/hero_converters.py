"""Converters for the selectable-hero keys of a blueprint (``[World]``, ``[Hero]``, ``[Kit]``).

Spec: ``docs/specs/selectable_protagonists.md``, section 10.
"""

from __future__ import annotations

import re
from typing import Any

from backend.engine.characters.sheet import normalize_tags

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


def removed_kit_extra(raw: str) -> dict[str, Any]:
    """``[Kit] extra:`` is gone: every hero lists its own starting items."""
    raise ValueError(
        f"'{raw.strip()}' is no longer supported: every hero has its own starting "
        "items; list them in that [Hero] block's 'inventory:' (and weapon/offhand/armor)"
    )
