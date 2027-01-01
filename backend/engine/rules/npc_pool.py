"""NPCs that come back: which ones are down, when they return and when copies may appear.

The session keeps, in ``entity_states["__npc_pool__"]``::

    {"scene": <last narrated scene>,
     "down": {ID: {"at": tick, "scene_id": "..."}},        # defeated or despawned NPCs
     "pending": {ID: {"due": tick, "scene_id": "...", "position": "..."}},
     "spawned_at": {ORIGINAL_ID: tick}}                    # for spawn cooldowns

Times are elapsed ticks, so they work with every time system. Scripts record ordered
``ScriptChangeset.npc_pool_ops`` (``scripting/npc_spawn.py``); every changeset applier replays
them with ``apply_npc_pool_ops`` *before* it applies entity updates. The turn side lives in
``engine/turn/npc_pool_flow.py``. Spec: docs/specs/npc_pool.md.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

NPC_POOL_STATE_KEY = "__npc_pool__"
# Scene of despawned NPCs (and destroyed items): no scene has this ID.
AWAY_SCENE_ID = "__DESTROYED__"
# Key in a copy's session entry that names the scene spawner it belongs to (rules/spawners.py).
SPAWNER_MARK = "spawner"
# Session-state keys of an NPC that describe a past fight. A fresh NPC starts without them.
RUNTIME_NPC_KEYS = frozenset(
    {
        "hp",
        "mana",
        "stamina",
        "is_defeated",
        "is_attackable",
        "attack_trigger_fired",
        "status_effects",
    }
)
_MAPS = ("down", "pending", "spawned_at")
# What other systems remember about a single NPC: (state key, name of its per-NPC map or None).
_NPC_RECORDS = (("__npc_memory__", None), ("__attitudes__", None), ("__routines__", "npcs"))


def read_npc_pool(entity_states: Any) -> dict[str, Any]:
    """An independent, normalized copy of the session's pool record."""
    raw = entity_states.get(NPC_POOL_STATE_KEY) if isinstance(entity_states, dict) else None
    data = deepcopy(raw) if isinstance(raw, dict) else {}
    for name in _MAPS:
        data[name] = data[name] if isinstance(data.get(name), dict) else {}
    return data


def _op_down(data: dict[str, Any], op: dict[str, Any]) -> None:
    data["pending"].pop(op["npc_id"], None)
    data["down"][op["npc_id"]] = {
        "at": int(op.get("at") or 0),
        "scene_id": str(op.get("scene_id") or ""),
    }


def _op_back(data: dict[str, Any], op: dict[str, Any]) -> None:
    data["down"].pop(op["npc_id"], None)
    data["pending"].pop(op["npc_id"], None)


def _op_schedule(data: dict[str, Any], op: dict[str, Any]) -> None:
    data["pending"][op["npc_id"]] = {
        "due": int(op.get("due") or 0),
        "scene_id": str(op.get("scene_id") or ""),
        "position": str(op.get("position") or ""),
    }


def _op_cancel(data: dict[str, Any], op: dict[str, Any]) -> None:
    data["pending"].pop(op["npc_id"], None)


def _op_spawned(data: dict[str, Any], op: dict[str, Any]) -> None:
    data["spawned_at"][op["npc_id"]] = int(op.get("at") or 0)


_OPS = {
    "down": _op_down,
    "back": _op_back,
    "schedule": _op_schedule,
    "cancel": _op_cancel,
    "spawned": _op_spawned,
}


def apply_npc_pool_op(data: dict[str, Any], op: dict[str, Any]) -> None:
    """Applies one operation to ``read_npc_pool`` data in place."""
    handler = _OPS.get(str(op.get("op") or ""))
    if handler is not None and op.get("npc_id"):
        handler(data, op)


def _forget_npc(entity_states: dict[str, Any], npc_id: str) -> None:
    """Drops what the session remembers about an NPC whose ID a new character takes over."""
    for state_key, map_name in _NPC_RECORDS:
        store = entity_states.get(state_key)
        if not isinstance(store, dict):
            continue
        records = store.get(map_name) if map_name else store
        if not isinstance(records, dict):
            continue
        kept = {k: v for k, v in records.items() if str(k).upper() != npc_id.upper()}
        entity_states[state_key] = {**store, map_name: kept} if map_name else kept


def rejoin_routine(entity_states: dict[str, Any], npc_id: str) -> None:
    """The next routine check puts the NPC where its daily routine wants it."""
    store = entity_states.get("__routines__")
    if not isinstance(store, dict):
        return
    npcs = store.get("npcs") or {}
    record = npcs.get(npc_id.upper())
    if not isinstance(record, dict):
        return
    kept = {k: v for k, v in record.items() if k not in ("key", "leaving")}
    entity_states["__routines__"] = {**store, "npcs": {**npcs, npc_id.upper(): kept}}


def clear_past_fight(entity_states: dict[str, Any], npc_id: str, *, as_new: bool = False) -> None:
    """Resets the NPC's fight state; ``as_new`` also its memory, attitude and routine record."""
    entry = entity_states.get(npc_id)
    if isinstance(entry, dict):
        entity_states[npc_id] = {k: v for k, v in entry.items() if k not in RUNTIME_NPC_KEYS}
    if as_new:
        entity_states.get(npc_id, {}).pop(SPAWNER_MARK, None)
        _forget_npc(entity_states, npc_id)


def apply_npc_pool_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays the ordered ``ScriptChangeset.npc_pool_ops`` in place (every changeset applier)."""
    valid = [op for op in ops or [] if isinstance(op, dict)]
    if not valid:
        return
    data = read_npc_pool(entity_states)
    for op in valid:
        apply_npc_pool_op(data, op)
        if op.get("op") != "back":
            continue
        clear_past_fight(entity_states, op["npc_id"], as_new=bool(op.get("as_new")))
        if op.get("rejoin_routine"):
            rejoin_routine(entity_states, op["npc_id"])
    entity_states[NPC_POOL_STATE_KEY] = data
