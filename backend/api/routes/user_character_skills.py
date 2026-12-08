"""Checks the talents and special actions of a library character before it is stored.

The "My characters" editor saves the whole sheet at once, so the script checks of the
adventure editor's own talent and special-action endpoints run here: every script and unlock
guard must pass the sandbox syntax check, and ids must be unique per list.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

from backend.api.routes.adventures.editor_special_actions import (
    MAX_SPECIAL_ACTIONS,
    script_syntax_errors,
)
from backend.api.routes.adventures.editor_talents import talent_syntax_errors
from backend.engine.rules.talents import MAX_TALENTS

_LISTS: tuple[tuple[str, str, int, Callable[[dict[str, Any]], list[str]]], ...] = (
    ("talents", "talent", MAX_TALENTS, talent_syntax_errors),
    ("special_actions", "special attack", MAX_SPECIAL_ACTIONS, script_syntax_errors),
)


def _entries(sheet: dict[str, Any], key: str) -> list[dict[str, Any]]:
    raw = sheet.get(key)
    return [entry for entry in (raw if isinstance(raw, list) else []) if isinstance(entry, dict)]


def _check_list(
    entries: list[dict[str, Any]],
    label: str,
    limit: int,
    errors_of: Callable[[dict[str, Any]], list[str]],
) -> None:
    if len(entries) > limit:
        raise HTTPException(status_code=400, detail=f"A character has at most {limit} {label}s.")
    seen: set[str] = set()
    for entry in entries:
        entry_id = str(entry.get("id") or "").strip().upper()
        if entry_id in seen:
            raise HTTPException(status_code=400, detail=f"Duplicate {label} id: {entry_id}")
        seen.add(entry_id)
        errors = errors_of(entry)
        if errors:
            name = entry.get("name") or entry_id or label
            raise HTTPException(status_code=400, detail=f"{name}: " + "; ".join(errors))


def check_skills(sheet: dict[str, Any]) -> None:
    """Raises 400 for a broken script, guard or a duplicate id in the sheet's skills."""
    for key, label, limit, errors_of in _LISTS:
        _check_list(_entries(sheet, key), label, limit, errors_of)
