"""Comparing the dotted versions of library entries."""

from __future__ import annotations

import re

_LEADING_NUMBER = re.compile(r"^\d+")


def version_tuple(value: str) -> tuple[int, ...]:
    """Parse a dotted version into integers, ignoring non-numeric suffixes.

    ``"0.7.0-beta"`` -> ``(0, 7, 0)``; ``"1.2rc1"`` -> ``(1, 2)``; garbage -> ``(0,)``.
    """
    parts: list[int] = []
    for segment in (value or "").strip().split("."):
        match = _LEADING_NUMBER.match(segment)
        if not match:
            break
        parts.append(int(match.group()))
        if match.end() != len(segment):
            break
    return tuple(parts) if parts else (0,)


def _padded(parts: tuple[int, ...], length: int) -> tuple[int, ...]:
    return parts + (0,) * (length - len(parts))


def is_version_at_least(current: str, required: str) -> bool:
    """Return True when ``current`` >= ``required`` (missing components count as 0)."""
    current_parts = version_tuple(current)
    required_parts = version_tuple(required)
    length = max(len(current_parts), len(required_parts))
    return _padded(current_parts, length) >= _padded(required_parts, length)


def is_newer_version(available: str, installed: str | None) -> bool:
    """True when ``available`` is a strictly higher version than an installed ``installed``.

    Nothing installed (``None``) is not an update.
    """
    if installed is None:
        return False
    return available != installed and is_version_at_least(available, installed)
