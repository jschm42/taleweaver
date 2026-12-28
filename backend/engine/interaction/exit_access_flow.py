"""Which exits of a session are closed right now (rules: ``engine/rules/exit_access.py``).

``closed_exits`` is the one check behind every way through an exit (``/traverse_exit``, the
REST traversal, Game Master moves, fast travel, the Play-Agent) and every list of exits
(prompts, exit tiles, map). It reads the database only when an exit has something to check.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.features.rules import are_opening_hours_enabled, is_exit_access_enabled
from backend.engine.party.follow import is_out_of_action
from backend.engine.rules.exit_access import (
    CLOSED,
    ClosedExit,
    access_override,
    closed_by_absence,
    closed_by_hours,
    exit_key,
    normalize_access,
)
from backend.engine.rules.game_clock import session_moment
from backend.engine.time.day_clock import DayMoment
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldEntity


@dataclass
class _Situation:
    """What the rules look at: time of day, carried items, where the named NPCs are."""

    moment: Optional[DayMoment]
    carried: set[str]
    npc_scenes: dict[str, str]


async def _carried_ids(db: AsyncSession, state: Any) -> set[str]:
    avatar = await db.get(Avatar, state.avatar_id) if state.avatar_id else None
    items = (avatar.inventory if avatar else None) or []
    return {str(i.get("id") or "").upper() for i in items if isinstance(i, dict)} - {""}


async def _npc_scenes(db: AsyncSession, state: Any, npc_ids: set[str]) -> dict[str, str]:
    """Scene of every named NPC that is visible and not defeated."""
    if not npc_ids:
        return {}
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == state.session_id, WorldEntity.entity_type == "NPC"
        )
    )
    states = state.entity_states if isinstance(state.entity_states, dict) else {}
    scenes: dict[str, str] = {}
    for row in res.scalars().all():
        entry = states.get(row.id) if isinstance(states.get(row.id), dict) else {}
        hidden = entry.get("is_hidden", row.is_hidden)
        if str(row.id).upper() not in npc_ids or hidden or is_out_of_action(states, row):
            continue
        scenes[str(row.id).upper()] = str(entry.get("current_scene_id") or row.current_scene_id)
    return scenes


def _closed_by_rule(world_exit: Any, access: dict[str, Any], now: _Situation) -> ClosedExit | None:
    if str(world_exit.item_to_unlock or "").strip().upper() in now.carried:
        return None
    npc_scene = now.npc_scenes.get(access.get("requires_npc_present", ""), "")
    # The NPC may stand on either side: a shopkeeper inside, a gate guard outside.
    present = npc_scene in (world_exit.from_scene_id, world_exit.to_scene_id)
    return closed_by_hours(access, now.moment) or closed_by_absence(access, present)


async def closed_exits(
    db: AsyncSession, state: Any, exits: Iterable[Any], adventure: Any = None
) -> dict[str, ClosedExit]:
    """``{exit id: ClosedExit}`` for the exits closed in their direction from -> to."""
    closed: dict[str, ClosedExit] = {}
    ruled: list[tuple[Any, dict[str, Any]]] = []
    for world_exit in exits:
        key = exit_key(world_exit.from_scene_id, world_exit.to_scene_id)
        override = access_override(state.entity_states, key)
        access = normalize_access(getattr(world_exit, "access", None))
        if override and override["mode"] == CLOSED:
            text = override.get("text") or (access or {}).get("closed_text") or "It is closed."
            closed[str(world_exit.id)] = ClosedExit(text)
        elif access and not override:
            ruled.append((world_exit, access))
    if not ruled:
        return closed
    if adventure is None:
        from backend.engine.sessions.session_adventure import load_session_adventure

        adventure = await load_session_adventure(db, state)
    if not is_exit_access_enabled(adventure):
        return closed
    npc_ids = {access.get("requires_npc_present", "") for _, access in ruled} - {""}
    now = _Situation(
        moment=session_moment(state, adventure) if are_opening_hours_enabled(adventure) else None,
        carried=await _carried_ids(db, state),
        npc_scenes=await _npc_scenes(db, state, npc_ids),
    )
    for world_exit, access in ruled:
        reason = _closed_by_rule(world_exit, access, now)
        if reason is not None:
            closed[str(world_exit.id)] = reason
    return closed


def _leads_out(world_exit: Any, scene_id: Any) -> bool:
    return str(world_exit.from_scene_id or "").upper() == str(scene_id or "").upper()


async def closed_on_way(
    db: AsyncSession, state: Any, world_exit: Any, from_scene_id: Any, adventure: Any = None
) -> Optional[ClosedExit]:
    """Why the way through ``world_exit`` out of ``from_scene_id`` is closed, or ``None``."""
    if not _leads_out(world_exit, from_scene_id):
        return None
    found = await closed_exits(db, state, [world_exit], adventure)
    return found.get(str(world_exit.id))


async def mark_closed_exits(
    db: AsyncSession,
    state: Any,
    exits: Iterable[Any],
    from_scene_id: Any,
    adventure: Any = None,
) -> None:
    """Sets ``closed_note`` on the exits leading out of a scene (mirrored ones stay open)."""
    rows = list(exits)
    # A mirrored exit is a transient copy without a rule; its script override is one-way too.
    closed = await closed_exits(
        db, state, [r for r in rows if _leads_out(r, from_scene_id)], adventure
    )
    for row in rows:
        entry = closed.get(str(row.id))
        row.closed_note = entry.note if entry else ""


async def mark_closed_edges(
    db: AsyncSession, state: Any, exits: Iterable[Any], map_dict: dict[str, Any]
) -> None:
    """Writes ``closed`` (the note) and ``closed_from`` (the outer scene) on a map's edges."""
    rows = list(exits)
    closed = await closed_exits(db, state, rows)
    notes = {
        exit_key(row.from_scene_id, row.to_scene_id): (row, closed[str(row.id)].note)
        for row in rows
        if str(row.id) in closed
    }
    # New dicts: the payload shares its edges with the stored WorldMap row.
    edges = [dict(edge) for edge in map_dict.get("edges") or []]
    for edge in edges:
        a, b = edge.get("from"), edge.get("to")
        # A two-way edge may be stored from the inner scene outwards.
        row, note = notes.get(exit_key(a, b)) or notes.get(exit_key(b, a)) or (None, None)
        edge["closed"] = note
        edge["closed_from"] = row.from_scene_id if row else None
    map_dict["edges"] = edges
