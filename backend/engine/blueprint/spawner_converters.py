"""Blueprint converter for a scene spawner.

``spawn: WOLF x3 | hours: 22:00-05:00 | days: sat, sun | respawn: 1d | at: between the willows |
if: tw.vars.get('pact') != True``
"""

from __future__ import annotations

import re
from typing import Any

from backend.engine.blueprint.access_converters import opening_days, opening_hours
from backend.engine.blueprint.converters import normalize_id
from backend.engine.rules.spawners import MAX_COUNT, normalize_spawner

_HEAD = re.compile(r"^(?P<npc>.+?)(?:\s+x\s*(?P<count>\d+))?$", re.IGNORECASE)
_OPTIONS: dict[str, tuple[str, Any]] = {
    "hours": ("open_hours", opening_hours),
    "days": ("days", opening_days),
    "respawn": ("respawn_after", str.strip),
    "at": ("position", str.strip),
    "position": ("position", str.strip),
    "if": ("guard_expression", str.strip),
}


def scene_spawner(raw: str) -> dict[str, Any]:
    head, *options = [part.strip() for part in raw.split("|")]
    match = _HEAD.match(head)
    if match is None:
        raise ValueError("expected 'NPC_ID' or 'NPC_ID x3'")
    count = int(match["count"] or 1)
    if not 1 <= count <= MAX_COUNT:
        raise ValueError(f"expected 1 to {MAX_COUNT} copies, got {count}")
    spawner: dict[str, Any] = {"npc_id": normalize_id(match["npc"]), "count": count}
    for option in filter(None, options):
        key, _, value = option.partition(":")
        if key.strip().lower() not in _OPTIONS or not value.strip():
            raise ValueError(f"unknown option '{option}'; use {', '.join(_OPTIONS)}")
        field, convert = _OPTIONS[key.strip().lower()]
        spawner[field] = convert(value)
    return normalize_spawner(spawner) or spawner
