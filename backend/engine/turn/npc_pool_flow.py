"""Carries out scheduled NPC returns (rules: ``engine/rules/npc_pool.py``).

* ``prepare_npc_pool``: before the narration of a player message. Whoever is due in the
  player's scene comes in visibly (a one-time reminder for the narration); a scene the player
  just entered is simply populated.
* ``settle_npc_pool``: with the time events (after the narration tick, travel, rest, debug and
  script clock changes). Notes new defeats and brings NPCs back out of the player's sight.

A defeated NPC never stands up before the player's eyes: it waits until the player has left.
Nothing happens during combat or while a choice is open; the due time is kept, so missed
returns are caught up.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.party.follow import is_out_of_action, place_entity
from backend.engine.rules.game_clock import get_elapsed_ticks
from backend.engine.rules.npc_pool import (
    NPC_POOL_STATE_KEY,
    clear_past_fight,
    read_npc_pool,
    rejoin_routine,
)
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.turn.spawner_flow import update_spawners
from backend.models.world_entity import WorldEntity, WorldScene

logger = logging.getLogger(__name__)


def note_defeats(states: dict[str, Any], pool: dict[str, Any], now: int) -> None:
    """Records when an NPC was defeated, and forgets those a script healed again."""
    down = pool["down"]
    for npc_id, entry in states.items():
        if not isinstance(entry, dict) or "is_defeated" not in entry:
            continue
        if entry["is_defeated"] and npc_id not in down:
            down[npc_id] = {"at": now, "scene_id": str(entry.get("current_scene_id") or "")}
        elif not entry["is_defeated"] and not entry.get("is_hidden"):
            down.pop(npc_id, None)
            pool["pending"].pop(npc_id, None)


def revive_npc(states: dict[str, Any], row: WorldEntity, scene_id: str, position: str) -> None:
    """A defeated or despawned NPC is back: full HP, no past fight, visible in ``scene_id``."""
    npc_id = str(row.id)
    clear_past_fight(states, npc_id)
    place_entity(states, row, npc_id, scene_id)
    row.hp = row.max_hp or row.hp
    row.is_hidden = False
    row.spatial_position = position or None
    states[npc_id].update(
        hp=row.hp, is_defeated=False, is_hidden=False, spatial_position=position or None
    )


class _PoolPass:
    """One look at everything that is due now; ``store`` writes the result."""

    def __init__(self, manager: Any) -> None:
        self.manager = manager
        self.state = manager.state
        self.states: dict[str, Any] = dict(self.state.entity_states or {})
        self.before = read_npc_pool(self.states)
        self.pool = read_npc_pool(self.states)
        self.player_scene = str(getattr(self.state, "current_scene_id", None) or "")
        self.now = get_elapsed_ticks(self.state)
        note_defeats(self.states, self.pool, self.now)
        self.changed = False

    def is_blocked(self) -> bool:
        """Nobody comes or goes during a fight or while a choice is open."""
        manager = self.manager
        return bool(pending_dialog(manager.state.entity_states)) or manager._has_combat_phase()

    def due(self) -> dict[str, dict[str, Any]]:
        pending = self.pool["pending"].items()
        return {npc_id: entry for npc_id, entry in pending if int(entry["due"]) <= self.now}

    async def rows(self, npc_ids: Any) -> dict[str, WorldEntity]:
        res = await self.manager.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.state.session_id, WorldEntity.id.in_(list(npc_ids))
            )
        )
        return {str(row.id): row for row in res.scalars().all()}

    async def scene_ids(self) -> dict[str, str]:
        res = await self.manager.db.execute(
            select(WorldScene.id).where(WorldScene.session_id == self.state.session_id)
        )
        return {str(scene_id).upper(): str(scene_id) for scene_id in res.scalars().all()}

    def return_scene(
        self, npc_id: str, entry: dict[str, Any], row: WorldEntity, scenes: dict[str, str]
    ) -> Optional[str]:
        down = self.pool["down"].get(npc_id) or {}
        wanted = entry["scene_id"] or down.get("scene_id") or row.current_scene_id or ""
        return scenes.get(str(wanted).upper())

    def lies_here(self, row: WorldEntity) -> bool:
        """Defeated in the scene the player is in."""
        entry = self.states.get(row.id) or {}
        scene_id = str(entry.get("current_scene_id") or row.current_scene_id or "")
        return scene_id == self.player_scene and is_out_of_action(self.states, row)

    def bring_back(self, npc_id: str, row: WorldEntity, scene_id: str) -> None:
        entry = self.pool["pending"].pop(npc_id)
        self.pool["down"].pop(npc_id, None)
        revive_npc(self.states, row, scene_id, entry["position"])
        if not entry["scene_id"]:
            rejoin_routine(self.states, npc_id)

    def revive(self, row: WorldEntity, scene_id: str, position: str) -> None:
        revive_npc(self.states, row, scene_id, position)

    def store(self) -> None:
        if self.pool == self.before and not self.changed:
            return
        self.states[NPC_POOL_STATE_KEY] = self.pool
        self.state.entity_states = self.states
        if hasattr(self.state, "_sa_instance_state"):
            flag_modified(self.state, "entity_states")


async def _return_due_npcs(run: _PoolPass, *, arrival: bool, settle: bool) -> list[str]:
    """Brings back who is due; returns the reminders for those the player sees coming."""
    due = run.due()
    if not due or run.is_blocked():
        return []
    rows, scenes = await run.rows(due), await run.scene_ids()
    notes: list[str] = []
    for npc_id, entry in due.items():
        row = rows.get(npc_id)
        scene_id = run.return_scene(npc_id, entry, row, scenes) if row else None
        if row is None or scene_id is None:
            logger.warning("[NPC pool] %s cannot return: NPC or scene is not in play", npc_id)
            run.pool["pending"].pop(npc_id)
            continue
        in_sight = scene_id == run.player_scene and not arrival
        # After the narration nobody can come in any more without the player being told.
        if in_sight and settle or run.lies_here(row) and not arrival:
            continue
        run.bring_back(npc_id, row, scene_id)
        if in_sight:
            notes.append(f"{row.name or npc_id} appears in this scene now.")
    return notes


async def prepare_npc_pool(manager: Any) -> list[str]:
    """Returns due for this message and the scene's spawners; gives one-time reminders for the narration."""
    run = _PoolPass(manager)
    arrival = run.pool.get("scene") != run.player_scene
    run.pool["scene"] = run.player_scene
    notes = await _return_due_npcs(run, arrival=arrival, settle=False)
    notes += await update_spawners(run, arrival=arrival, settle=False)
    run.store()
    return notes


async def settle_npc_pool(manager: Any) -> None:
    """Notes new defeats and carries out due returns the player does not see."""
    run = _PoolPass(manager)
    await _return_due_npcs(run, arrival=False, settle=True)
    await update_spawners(run, arrival=False, settle=True)
    run.store()


def forget_pool_scene(state: Any) -> None:
    """After a time skip the next narration treats the scene like a new arrival."""
    states = dict(state.entity_states or {})
    if NPC_POOL_STATE_KEY not in states:
        return
    pool = read_npc_pool(states)
    pool.pop("scene", None)
    states[NPC_POOL_STATE_KEY] = pool
    state.entity_states = states
