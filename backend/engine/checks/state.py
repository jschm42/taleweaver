"""What a session remembers about checks (``entity_states["__checks__"]``).

* ``failed``: checks that failed, with a fingerprint of the hero's situation. While the
  fingerprint is the same, the same attempt has the same result and is not rolled again.
* ``solved``: authored checks (``checks/authored.py``) the player has passed.
* ``forced``: the die the next check shows (``/debug dice N``).
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Iterable, Mapping
from typing import Any

CHECKS_KEY = "__checks__"
MAX_REMEMBERED = 40


def _record(entity_states: Any) -> dict[str, Any]:
    raw = entity_states.get(CHECKS_KEY) if isinstance(entity_states, Mapping) else None
    return dict(raw) if isinstance(raw, Mapping) else {}


def _store(state: Any, record: dict[str, Any]) -> None:
    entity_states = dict(state.entity_states or {})
    entity_states.pop(CHECKS_KEY, None)
    if record:
        entity_states[CHECKS_KEY] = record
    # A new dict: SQLAlchemy sees the change without flag_modified.
    state.entity_states = entity_states


def force_next_die(state: Any, die: int) -> None:
    _store(state, {**_record(state.entity_states), "forced": die})


def roll_die(state: Any) -> int:
    """The d20 of a check; uses up a die forced by ``/debug dice``."""
    record = _record(state.entity_states)
    forced = record.pop("forced", None)
    if isinstance(forced, int) and 1 <= forced <= 20:
        _store(state, record)
        return forced
    return random.randint(1, 20)


def situation(state: Any, avatar: Any, attributes: Mapping[str, Any], *extra: Any) -> str:
    """Fingerprint of what makes a second attempt worthwhile: items, chapter, attributes.

    ``extra``: whatever else counts for this check, e.g. an NPC's attitude.
    """
    items = sorted(
        str(item.get("id") or item.get("name") or "")
        for item in (getattr(avatar, "inventory", None) or [])
        if isinstance(item, Mapping)
    )
    facts = [
        items,
        getattr(state, "active_sequence_id", None),
        sorted((key, value) for key, value in attributes.items() if isinstance(value, int)),
        list(extra),
    ]
    return hashlib.sha256(json.dumps(facts, default=str).encode()).hexdigest()[:12]


def _keys(ids: Iterable[Any]) -> list[str]:
    return sorted({str(i).strip().upper() for i in ids if str(i or "").strip()})


def has_failed(state: Any, scene_id: Any, stat: str, ids: Iterable[Any], fingerprint: str) -> bool:
    """Whether the same attempt already failed and nothing has changed since.

    An attempt is the same when it uses the same attribute on one of the same targets in the
    same scene. Without targets there is nothing to compare, so it is always a new attempt.
    """
    wanted = set(_keys(ids))
    for entry in _record(state.entity_states).get("failed") or []:
        same = entry.get("scene") == scene_id and entry.get("stat") == stat
        if same and entry.get("situation") == fingerprint and wanted & set(entry.get("ids") or []):
            return True
    return False


def remember_failure(
    state: Any, scene_id: Any, stat: str, ids: Iterable[Any], fingerprint: str
) -> None:
    keys = _keys(ids)
    if not keys:
        return
    record = _record(state.entity_states)
    entry = {
        "scene": scene_id,
        "stat": stat,
        "ids": keys,
        "situation": fingerprint,
    }
    record["failed"] = [*(record.get("failed") or []), entry][-MAX_REMEMBERED:]
    _store(state, record)


def solved_checks(entity_states: Any) -> list[str]:
    """Keys of the authored checks the player has passed; they are not offered again."""
    return list(_record(entity_states).get("solved") or [])


def remember_success(state: Any, key: str) -> None:
    record = _record(state.entity_states)
    record["solved"] = [*(k for k in record.get("solved") or [] if k != key), key]
    _store(state, record)
