"""How much of the protagonist's talents and special actions a prompt carries (issue #183).

Three detail levels:

* ``full``: every field the entry has (empty ones left out); Pass 1 in combat or when the
  player names an ability, so cost and limits can be judged.
* ``short``: name and a clipped description; Pass 2 always, enough for the narration.
* ``names``: names only; Pass 1 otherwise.

Only the prompt changes: the stored sheet and the gameplay checks stay as they are.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

ABILITY_FULL = "full"
ABILITY_SHORT = "short"
ABILITY_NAMES = "names"
SHORT_DESCRIPTION_CHARS = 100
MIN_NAME_MATCH_CHARS = 3
ABILITY_KEYS = ("talents", "special_actions")


def _is_empty(value: Any) -> bool:
    if value is None or value is False:
        return True
    return isinstance(value, (str, list, dict)) and not value


def _ability_name(entry: Mapping[str, Any]) -> str:
    return str(entry.get("name") or entry.get("id") or "").strip()


def _clip(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= SHORT_DESCRIPTION_CHARS:
        return text
    return text[: SHORT_DESCRIPTION_CHARS - 3].rstrip() + "..."


def _compact_entry(entry: Mapping[str, Any], detail: str) -> Any:
    if detail == ABILITY_NAMES:
        return _ability_name(entry)
    if detail == ABILITY_SHORT:
        short = {
            "name": _ability_name(entry),
            "description": _clip(str(entry.get("description") or "")),
        }
        return {key: value for key, value in short.items() if not _is_empty(value)}
    return {key: value for key, value in entry.items() if not _is_empty(value)}


def compact_abilities(entries: Any, detail: str) -> list[Any]:
    """The entries of one list at the given detail level; malformed items are skipped."""
    if not isinstance(entries, list):
        return []
    return [
        _compact_entry(entry, detail)
        for entry in entries
        if isinstance(entry, Mapping) and _ability_name(entry)
    ]


def ability_entries(stats: Any) -> list[Mapping[str, Any]]:
    """Every talent and special action of an avatar's ``stats``."""
    if not isinstance(stats, Mapping):
        return []
    return [
        entry
        for key in ABILITY_KEYS
        for entry in (stats.get(key) or [])
        if isinstance(entry, Mapping)
    ]


def named_in_message(message: str, entries: Iterable[Mapping[str, Any]]) -> bool:
    """Whether the player's message mentions one of the abilities by name.

    Only a prompt-size decision: a miss leaves Pass 1 with the names, never blocks an action.
    """
    text = (message or "").casefold()
    if not text:
        return False
    for entry in entries:
        name = _ability_name(entry).casefold()
        if len(name) >= MIN_NAME_MATCH_CHARS and name in text:
            return True
    return False


def mechanics_detail(stats: Any, user_message: str, in_combat: bool) -> str:
    """Pass 1: full details in combat or when an ability is named, names otherwise."""
    if in_combat:
        return ABILITY_FULL
    if named_in_message(user_message, ability_entries(stats)):
        return ABILITY_FULL
    return ABILITY_NAMES


def sheet_stats(stats: Mapping[str, Any], detail: str) -> dict[str, Any]:
    """A copy of the sheet's stats with the ability lists at the given detail level."""
    result = dict(stats)
    for key in ABILITY_KEYS:
        if key in result:
            result[key] = compact_abilities(result[key], detail)
    return result
