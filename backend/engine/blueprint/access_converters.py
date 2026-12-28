"""Blueprint converters for an exit's opening hours: ``open_hours: 08:00-12:00, 14:00-18:00``."""

from __future__ import annotations

from backend.engine.rules.exit_access import MAX_HOURS, normalize_hours
from backend.engine.rules.npc_routines import parse_days


def opening_hours(raw: str) -> list[list[str]]:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    hours = normalize_hours(parts)
    if not parts or len(hours) != len(parts):
        raise ValueError(
            f"expected up to {MAX_HOURS} spans like '08:00-12:00, 14:00-18:00', got '{raw.strip()}'"
        )
    return hours


def opening_days(raw: str) -> list[str]:
    days = parse_days(raw)
    if not days and raw.strip().lower() not in ("daily", "all", "every day", "mon-sun"):
        raise ValueError(f"unknown days '{raw.strip()}'; use e.g. 'mon-fri' or 'sat, sun'")
    return days
