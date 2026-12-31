"""Finds where an element of the adventure is used, without asking a model."""

import re
from collections.abc import Iterator
from typing import Any

from backend.api.routes.adventures.editing.assistant_world import WorldRow

_SNIPPET_RADIUS = 80
_MAX_REFERENCES = 40


def _strings(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Every string in a nested value (dict keys included) with its field path."""
    if isinstance(value, str):
        yield path, value
        return
    if isinstance(value, dict):
        for key, child in value.items():
            yield path, str(key)
            yield from _strings(child, f"{path}.{key}" if path else str(key))
        return
    if isinstance(value, list):
        for child in value:
            yield from _strings(child, path)


def _snippet(text: str, match: re.Match[str]) -> str:
    start = max(match.start() - _SNIPPET_RADIUS, 0)
    end = match.end() + _SNIPPET_RADIUS
    return " ".join(text[start:end].split())


def _row_references(row: WorldRow, pattern: re.Pattern[str]) -> Iterator[str]:
    seen: set[str] = set()
    for path, text in _strings(row.data):
        match = pattern.search(text)
        if match is None or path in seen:
            continue
        seen.add(path)
        yield f"- {row.kind}:{row.id} ({row.name}) {path}: {_snippet(text, match)}"


def find_references(rows: list[WorldRow], target: WorldRow) -> list[str]:
    """One line per field of another element that names ``target`` by its id."""
    pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(target.id)}(?![A-Za-z0-9_])")
    lines: list[str] = []
    for row in rows:
        if row is target:
            continue
        lines.extend(_row_references(row, pattern))
        if len(lines) >= _MAX_REFERENCES:
            return [*lines[:_MAX_REFERENCES], "- ... more places are not listed"]
    return lines
