"""Scene spawners: places that fill with copies of an NPC on their own.

``WorldScene.spawners`` (JSON list, at most ``MAX_SPAWNERS``)::

    [{"id": "wolves", "npc_id": "WOLF", "count": 3, "position": "between the willows",
      "open_hours": [["22:00", "05:00"]], "days": ["SAT"],
      "guard_expression": "tw.vars.get('pact') != True", "respawn_after": "1d"}]

While the hours and the guard allow it, up to ``count`` copies are in the scene; otherwise the
living ones leave. A defeated or despawned copy is replaced once ``respawn_after`` has passed,
without it never. Hours that cannot be judged (no clock with a time of day) never close a
spawner. Everything here is pure; the session side is ``engine/turn/spawner_flow.py``.
Spec: docs/specs/npc_pool.md.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.exit_access import closed_by_hours, normalize_hours
from backend.engine.rules.npc_routines import parse_days
from backend.engine.time.day_clock import DayMoment

SPAWNERS_KEY = "spawners"
MAX_SPAWNERS = 6
MAX_COUNT = 10
MAX_POSITION = 255
_TEXT_LIMITS = {"position": MAX_POSITION, "guard_expression": 2000, "respawn_after": 40}


def _count(raw: Any) -> int:
    try:
        return max(1, min(MAX_COUNT, int(raw)))
    except (TypeError, ValueError):
        return 1


def normalize_spawner(raw: Any) -> Optional[dict[str, Any]]:
    """One stored spawner, or ``None`` without an NPC."""
    if not isinstance(raw, dict):
        return None
    npc_id = str(raw.get("npc_id") or "").replace("##", "").strip().upper()
    if not npc_id:
        return None
    spawner: dict[str, Any] = {
        "id": str(raw.get("id") or npc_id).strip().lower()[:50],
        "npc_id": npc_id,
        "count": _count(raw.get("count")),
    }
    hours, days = normalize_hours(raw.get("open_hours")), parse_days(raw.get("days"))
    if days and not hours:
        hours = [["00:00", "00:00"]]
    spawner.update({key: value for key, value in (("open_hours", hours), ("days", days)) if value})
    for key, limit in _TEXT_LIMITS.items():
        if text := str(raw.get(key) or "").strip()[:limit]:
            spawner[key] = text
    return spawner


def normalize_spawners(raw: Any) -> Optional[list[dict[str, Any]]]:
    """The stored list with unique ids; ``None`` when there is none (the column stays empty)."""
    spawners: list[dict[str, Any]] = []
    for entry in raw if isinstance(raw, list) else []:
        spawner = normalize_spawner(entry)
        if spawner is None or len(spawners) == MAX_SPAWNERS:
            continue
        taken = {known["id"] for known in spawners}
        base, number = spawner["id"], 2
        while spawner["id"] in taken:
            spawner["id"] = f"{base}_{number}"
            number += 1
        spawners.append(spawner)
    return spawners or None


def rename_spawner_npc(raw: Any, old_id: str, new_id: str) -> Optional[list[dict[str, Any]]]:
    """The list with the renamed NPC, or ``None`` when no spawner names ``old_id``."""
    spawners = normalize_spawners(raw) or []
    if all(spawner["npc_id"] != old_id.upper() for spawner in spawners):
        return None
    return [
        {**s, "npc_id": new_id.upper() if s["npc_id"] == old_id.upper() else s["npc_id"]}
        for s in spawners
    ]


def switch_clock_on_for_spawners(manifest: dict[str, Any]) -> None:
    """A generated world with spawner hours gets the clock, without which they do nothing."""
    scenes = [entry for entry in manifest.get("scenes") or [] if isinstance(entry, dict)]
    spawners = [s for scene in scenes for s in normalize_spawners(scene.get(SPAWNERS_KEY)) or []]
    if any(spawner.get("open_hours") for spawner in spawners):
        manifest["clock_enabled"] = True


def spawner_mark(scene_id: str, spawner_id: str) -> str:
    return f"{scene_id}:{spawner_id}"


def is_in_hours(spawner: dict[str, Any], moment: Optional[DayMoment]) -> bool:
    return closed_by_hours(spawner, moment) is None
