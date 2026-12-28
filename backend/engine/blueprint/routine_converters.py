"""Blueprint converter for one window of an NPC's daily routine.

``routine: 08:00-18:00 = BAKERY | kneading dough | days: mon-fri | at: behind the counter |
wears: a white apron``
"""

from __future__ import annotations

from typing import Any

from backend.engine.blueprint.converters import normalize_id
from backend.engine.rules.npc_routines import normalize_window
from backend.engine.time.day_windows import parse_clock, parse_days

_OPTIONS = {
    "days": "days",
    "day": "days",
    "at": "position",
    "position": "position",
    "activity": "activity",
    "wears": "outfit",
    "outfit": "outfit",
}


def _times(raw: str) -> tuple[str, str]:
    start, separator, end = (part.strip() for part in raw.partition("-"))
    if raw.strip().lower() in ("always", "all day"):
        return "00:00", "00:00"
    if not separator or parse_clock(start) is None or parse_clock(end) is None:
        raise ValueError(f"expected times like '08:00-18:00', got '{raw.strip()}'")
    return start, end


def _apply_option(window: dict[str, Any], option: str) -> None:
    key, separator, value = option.partition(":")
    field = _OPTIONS.get(key.strip().lower()) if separator else None
    if field is None:
        # A part without a known option is the activity.
        window["activity"] = option
        return
    if field == "days" and not parse_days(value) and value.strip().lower() not in ("daily", "all"):
        raise ValueError(f"unknown days '{value.strip()}'; use e.g. 'mon-fri' or 'sat, sun'")
    window[field] = value.strip()


def routine_window(raw: str) -> dict[str, Any]:
    """``08:00-18:00 = SCENE | activity | days: ... | at: ... | wears: ...`` -> stored window."""
    head, *options = [part.strip() for part in raw.split("|")]
    times, separator, scene = head.partition("=")
    if not separator or not scene.strip():
        raise ValueError(f"expected '08:00-18:00 = SCENE_ID', got '{head}'")
    start, end = _times(times)
    window: dict[str, Any] = {"from": start, "to": end, "scene_id": normalize_id(scene)}
    for option in filter(None, options):
        _apply_option(window, option)
    stored = normalize_window(window)
    if stored is None:
        raise ValueError(f"unreadable routine window '{head}'")
    return stored
