"""Blueprint converters for the opening hours of an exit.

``open_hours: 08:00-12:00, 14:00-18:00 | days: mon-fri``
"""

from __future__ import annotations

from typing import Any

from backend.engine.rules.exit_access import MAX_OPEN_WINDOWS, normalize_access
from backend.engine.time.day_windows import parse_days


def open_hours(raw: str) -> dict[str, Any]:
    """Opening hours with optional weekdays -> the ``access.open_hours`` and ``access.days`` fields."""
    head, *options = [part.strip() for part in raw.split("|")]
    spans = [span.strip() for span in head.split(",") if span.strip()]
    fields: dict[str, Any] = {"open_hours": spans}
    for option in filter(None, options):
        key, _, value = option.partition(":")
        if key.strip().lower() not in ("days", "day"):
            raise ValueError(f"unknown option '{option}'; use e.g. 'days: mon-fri'")
        fields["days"] = _days(value)
    access = normalize_access(fields) or {}
    if not spans or len(access.get("open_hours") or []) != len(spans):
        raise ValueError(
            f"expected up to {MAX_OPEN_WINDOWS} times like '08:00-18:00', got '{head}'"
        )
    return {f"access.{key}": value for key, value in access.items()}


def _days(raw: str) -> list[str]:
    days = parse_days(raw)
    if not days and raw.strip().lower() not in ("daily", "all"):
        raise ValueError(f"unknown days '{raw.strip()}'; use e.g. 'mon-fri' or 'sat, sun'")
    return days
