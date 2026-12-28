"""Loads the :class:`ExitGate` of a session: clock, NPC positions, carried keys, script overrides.

Every place that lets the player use an exit asks the gate: ``/traverse_exit``, the REST
traverse endpoint, Game Master scene changes (Pass 1.5), fast travel and the Play-Agent. The
prompt, the exit tiles and the map show the same result.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Optional

from sqlalchemy import select

from backend.engine.features.rules import is_exit_access_enabled, is_exit_clock_enabled
from backend.engine.party.follow import is_out_of_action
from backend.engine.rules.exit_access import (
    Closure,
    ExitGate,
    access_of,
    read_overrides,
    route_key,
)
from backend.engine.rules.game_clock import session_moment
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldEntity


def _npc_scene(states: dict[str, Any], row: WorldEntity) -> str:
    """Where the NPC is; "" when it is hidden or defeated."""
    entry = states.get(row.id)
    entry = entry if isinstance(entry, dict) else {}
    if entry.get("is_hidden", row.is_hidden) or is_out_of_action(states, row):
        return ""
    return str(entry.get("current_scene_id") or row.current_scene_id or "")


async def _npc_scenes(db: Any, state: Any, npc_ids: set[str]) -> dict[str, str]:
    if not npc_ids:
        return {}
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == state.session_id, WorldEntity.entity_type == "NPC"
        )
    )
    states = state.entity_states or {}
    return {
        str(row.id).upper(): _npc_scene(states, row)
        for row in res.scalars().all()
        if str(row.id).upper() in npc_ids
    }


async def _carried_item_ids(db: Any, state: Any) -> frozenset[str]:
    avatar = await db.get(Avatar, state.avatar_id) if state.avatar_id else None
    items = (avatar.inventory if avatar else None) or []
    return frozenset(
        str(item["id"]).strip().upper()
        for item in items
        if isinstance(item, dict) and item.get("id")
    )


async def load_exit_gate(
    db: Any, state: Any, exits: Iterable[Any], adventure: Any = None
) -> ExitGate:
    """The gate for ``exits``; costs no query when none of them has access rules."""
    rules = [access for access in (access_of(row) for row in exits) if access]
    overrides = read_overrides(getattr(state, "entity_states", None))
    if not rules and not overrides:
        return ExitGate()
    if adventure is None:
        from backend.engine.sessions.session_adventure import load_session_adventure

        adventure = await load_session_adventure(db, state)
    if not is_exit_access_enabled(adventure):
        return ExitGate()
    npc_ids = {str(rule.get("requires_npc_present") or "").upper() for rule in rules} - {""}
    return ExitGate(
        enabled=True,
        moment=session_moment(state, adventure) if is_exit_clock_enabled(adventure) else None,
        npc_scenes=await _npc_scenes(db, state, npc_ids),
        item_ids=await _carried_item_ids(db, state) if rules else frozenset(),
        overrides=overrides,
    )


async def exit_closure(
    db: Any, state: Any, world_exit: Any, from_scene_id: Any, adventure: Any = None
) -> Optional[Closure]:
    """Why one exit is closed for the player coming from ``from_scene_id``, or ``None``."""
    gate = await load_exit_gate(db, state, [world_exit], adventure)
    return gate.closure(world_exit, from_scene_id)


async def mark_closed_exits(
    db: Any, state: Any, exits: Sequence[Any], adventure: Any = None
) -> None:
    """Sets the transient ``closure`` on exits leading out of the player's scene."""
    gate = await load_exit_gate(db, state, exits, adventure)
    for row in exits:
        row.closure = gate.closure(row)


def _edge_closure(edge: dict[str, Any], found: dict[Any, dict[str, str]]) -> Any:
    """By exit id; edges stored without one are matched by their two scenes."""
    if edge.get("id"):
        return found.get(str(edge["id"]))
    start, end = edge.get("from"), edge.get("to")
    return found.get(route_key(start, end)) or found.get(route_key(end, start))


async def attach_closures(
    db: Any, state: Any, map_dict: dict[str, Any], exits: Sequence[Any], adventure: Any = None
) -> dict[str, Any]:
    """Adds ``closed`` to every map edge: ``{from, text, opens_at, opens_day}`` or ``None``.

    ``from`` is the scene id from which the way is closed. The edges are copied, so the state of
    the moment never reaches the stored map.
    """
    gate = await load_exit_gate(db, state, exits, adventure)
    found: dict[Any, dict[str, str]] = {}
    for row in exits:
        for start in (row.from_scene_id, row.to_scene_id):
            closure = gate.closure(row, start)
            if closure is not None:
                closed = {"from": str(start), **closure.as_dict()}
                found[str(row.id)] = closed
                found[route_key(row.from_scene_id, row.to_scene_id)] = closed
                break
    map_dict["edges"] = [
        {**edge, "closed": _edge_closure(edge, found)} for edge in map_dict.get("edges") or []
    ]
    return map_dict
