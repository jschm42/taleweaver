"""Blueprint values for resting rules (``[World]``) and TIME_SKIP items."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.engine.blueprint.converters import boolean, ident_list
from backend.engine.blueprint.field_spec_base import FieldSpec

_RESOURCES = ("hp", "stamina", "mana")


def _ends(raw: str) -> tuple[str, str]:
    low, separator, high = (part.strip() for part in raw.partition(".."))
    if not (low and separator and high):
        raise ValueError(f"expected a range such as '30m .. 12h', got '{raw.strip()}'")
    return low, high


def rest_range(raw: str) -> dict[str, Any]:
    """``30m .. 12h`` -> shortest and longest ``/rest``."""
    low, high = _ends(raw)
    return {"resting.min_duration": low, "resting.max_duration": high}


def free_time(raw: str) -> dict[str, Any]:
    """``-12h .. 12h`` -> the item's free choice."""
    low, high = _ends(raw)
    return {
        "time_skip.free_choice": True,
        "time_skip.min_duration": low,
        "time_skip.max_duration": high,
    }


def time_option(raw: str) -> dict[str, str]:
    """``Sleep for 6 hours | 6h`` -> one ready-made choice; the label may be left out."""
    label, separator, duration = (part.strip() for part in raw.partition("|"))
    duration = duration if separator else label
    if not duration:
        raise ValueError("an option needs a duration, such as 'Sleep for 6 hours | 6h'")
    return {"label": label or duration, "duration": duration}


def _recovery(block: str) -> Callable[[str], dict[str, Any]]:
    def convert(raw: str) -> dict[str, Any]:
        """``hp 10, stamina 20`` -> percent of the maximum per hour."""
        gains: dict[str, Any] = {}
        for part in raw.split(","):
            name, _, amount = part.strip().lower().partition(" ")
            share = amount.strip().rstrip("%")
            if name not in _RESOURCES or not share.isdigit() or int(share) > 100:
                raise ValueError(f"expected e.g. 'hp 10, stamina 20', got '{part.strip()}'")
            gains[f"{block}.effects.{name}_per_hour"] = int(share)
        return gains

    return convert


def _effect_keys(block: str) -> dict[str, FieldSpec]:
    return {
        "rest_recovery": FieldSpec("*", _recovery(block)),
        "rest_effects": FieldSpec(f"{block}.effects.apply_status_effects", ident_list),
        "rest_cures": FieldSpec(f"{block}.effects.cure_status_effects", ident_list),
        "rest_min": FieldSpec(f"{block}.effects.min_duration"),
    }


WORLD_REST_KEYS: dict[str, FieldSpec] = {
    "resting": FieldSpec("resting.enabled", boolean),
    "rest_command": FieldSpec("resting.command_enabled", boolean),
    "rest_range": FieldSpec("*", rest_range),
    **_effect_keys("resting"),
}
ITEM_REST_KEYS: dict[str, FieldSpec] = {
    "option": FieldSpec("time_skip.options", time_option, repeat=True),
    "free_time": FieldSpec("*", free_time),
    **_effect_keys("time_skip"),
}
