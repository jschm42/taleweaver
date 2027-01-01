"""Fills and empties the places of scene spawners (rules: ``engine/rules/spawners.py``).

Called by the two passes of ``npc_pool_flow``, which know what the player sees:

* before the narration, a scene the player just entered is simply populated; while the player
  stays, copies come and go visibly, with a one-time reminder for the narration;
* with the time events every other scene is brought up to date.

Copies carry ``entity_states[<copy>]["spawner"]``. A copy that left is reused as a new
character, so places do not pile up rows. The active companion is never sent away.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy import select

from backend.engine.features.rules import are_spawners_enabled, is_clock_running
from backend.engine.interaction.script_item_apply import add_clone_states, insert_clone_rows
from backend.engine.interaction.switch_service import SwitchService
from backend.engine.party.follow import is_out_of_action, place_entity
from backend.engine.party.party_state import read_party
from backend.engine.rules.game_clock import session_moment, session_time_config, session_time_system
from backend.engine.rules.npc_pool import AWAY_SCENE_ID, SPAWNER_MARK, clear_past_fight
from backend.engine.rules.spawners import (
    is_in_hours,
    normalize_spawners,
    spawner_mark,
)
from backend.engine.time.adapter import parse_to_ticks
from backend.models.world_entity import WorldEntity, WorldScene

logger = logging.getLogger(__name__)

_MAX_ID_LENGTH = 50


async def _spawner_scenes(manager: Any) -> dict[str, list[dict[str, Any]]]:
    if getattr(manager, "db", None) is None:
        return {}
    res = await manager.db.execute(
        select(WorldScene.id, WorldScene.spawners).where(
            WorldScene.session_id == manager.state.session_id
        )
    )
    found = {str(row.id): normalize_spawners(row.spawners) for row in res.all()}
    return {scene_id: spawners for scene_id, spawners in found.items() if spawners}


class _SpawnerPass:
    """One look at the spawners; changes land in ``run.states`` / ``run.pool`` and the rows."""

    def __init__(
        self, run: Any, rows: dict[str, WorldEntity], *, arrival: bool, settle: bool
    ) -> None:
        self.run = run
        self.manager = run.manager
        self.rows = rows
        self.arrival = arrival
        self.settle = settle
        self.companion = str(read_party(run.states).active_id or "").upper()
        self.notes: list[str] = []
        adventure = self.manager.adventure
        clock = is_clock_running(adventure)
        self.moment = session_moment(run.state, adventure) if clock else None
        self._context: Any = None

    async def _is_open(self, spawner: dict[str, Any]) -> bool:
        if not is_in_hours(spawner, self.moment):
            return False
        expression = spawner.get("guard_expression")
        if not expression:
            return True
        if self._context is None:
            self._context = await self.manager._build_script_context()
        passed, detail = SwitchService.evaluate_gate_expression(expression, self._context)
        if not passed:
            logger.debug("[Spawner] Guard of '%s' unmet: %s", spawner["id"], detail)
        return bool(passed)

    def _scene_of(self, row: WorldEntity) -> str:
        entry = self.run.states.get(row.id) or {}
        return str(entry.get("current_scene_id") or row.current_scene_id or "")

    def _copies(self, mark: str) -> list[WorldEntity]:
        marks = self.run.states
        return [r for i, r in self.rows.items() if (marks.get(i) or {}).get(SPAWNER_MARK) == mark]

    def _in_sight(self, scene_id: str) -> bool:
        return scene_id == self.run.player_scene and not self.arrival

    # --- leaving ---------------------------------------------------------------------------

    def _empty(self, mark: str) -> None:
        for row in self._copies(mark):
            scene_id = self._scene_of(row)
            is_companion = str(row.id).upper() == self.companion
            if scene_id == AWAY_SCENE_ID or is_companion or is_out_of_action(self.run.states, row):
                continue
            if self._in_sight(scene_id) and self.settle:
                # After the narration nobody can leave any more without the player being told.
                continue
            if self._in_sight(scene_id):
                self.notes.append(f"{row.name or row.id} leaves this scene now.")
            place_entity(self.run.states, row, str(row.id), AWAY_SCENE_ID)
            self.run.states[str(row.id)]["is_hidden"] = True
            row.is_hidden = True
            self.run.changed = True

    # --- coming ----------------------------------------------------------------------------

    def _is_rested(self, row: WorldEntity, spawner: dict[str, Any]) -> bool:
        """Whether the place of a copy that is down or away may be filled again."""
        down = self.run.pool["down"].get(str(row.id))
        if down is None:
            # Away because the hours ended, not because something happened to it.
            return self._scene_of(row) == AWAY_SCENE_ID
        adventure = self.manager.adventure
        wait = parse_to_ticks(
            spawner.get("respawn_after"),
            session_time_system(self.run.state, adventure),
            session_time_config(self.run.state, adventure),
        )
        if wait is None or self.run.now - int(down["at"]) < wait:
            return False
        # Nobody stands up again before the player's eyes.
        return self.arrival or not self.run.lies_here(row)

    def _free_id(self, npc_id: str) -> str:
        taken = {str(i).upper() for i in (*self.rows, *self.run.states)}
        stem, number = npc_id[: _MAX_ID_LENGTH - 4], 1
        while f"{stem}_{number}".upper() in taken:
            number += 1
        return f"{stem}_{number}"

    def _renew(self, row: WorldEntity, scene_id: str, spawner: dict[str, Any]) -> None:
        npc_id = str(row.id)
        self.run.pool["down"].pop(npc_id, None)
        self.run.pool["pending"].pop(npc_id, None)
        self.run.revive(row, scene_id, spawner.get("position") or "")
        clear_past_fight(self.run.states, npc_id, as_new=True)
        self.run.states[npc_id].update(hp=row.hp, is_defeated=False)

    async def _create(self, scene_id: str, spawner: dict[str, Any]) -> Optional[WorldEntity]:
        source = next((i for i in self.rows if i.upper() == spawner["npc_id"]), None)
        if source is None:
            logger.warning("[Spawner] '%s' names no NPC of this session", spawner["npc_id"])
            return None
        states, new_id = self.run.states, self._free_id(source)
        clone = {
            "source_id": source,
            "new_id": new_id,
            "current_scene_id": scene_id,
            "is_hidden": False,
            "fresh_npc": True,
        }
        add_clone_states(states, [clone])
        states[new_id]["spatial_position"] = spawner.get("position")
        session_id = self.run.state.session_id
        row = (await insert_clone_rows(self.manager.db, session_id, [clone], states))[0]
        self.rows[new_id] = row
        return row

    async def _fill(self, scene_id: str, spawner: dict[str, Any], mark: str) -> None:
        copies = self._copies(mark)
        rested = [row for row in copies if self._is_rested(row, spawner)]
        for _ in range(spawner["count"] - len(copies) + len(rested)):
            if rested:
                row: Optional[WorldEntity] = rested.pop(0)
                self._renew(row, scene_id, spawner)
            else:
                row = await self._create(scene_id, spawner)
            if row is None:
                return
            self.run.states[str(row.id)][SPAWNER_MARK] = mark
            self.run.changed = True
            if self._in_sight(scene_id):
                self.notes.append(f"{row.name or row.id} appears in this scene now.")

    async def update(self, scene_id: str, spawner: dict[str, Any]) -> None:
        mark = spawner_mark(scene_id, spawner["id"])
        if await self._is_open(spawner):
            await self._fill(scene_id, spawner, mark)
        else:
            self._empty(mark)


async def update_spawners(run: Any, *, arrival: bool, settle: bool) -> list[str]:
    """Brings the spawners up to date; returns reminders for what the player sees.

    Before the narration only the player's scene is looked at, afterwards all the others.
    """
    if not are_spawners_enabled(run.manager.adventure):
        return []
    scenes = {
        scene_id: spawners
        for scene_id, spawners in (await _spawner_scenes(run.manager)).items()
        if (scene_id == run.player_scene) != settle
    }
    if not scenes or run.is_blocked():
        return []
    res = await run.manager.db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == run.state.session_id, WorldEntity.entity_type == "NPC"
        )
    )
    rows = {str(row.id): row for row in res.scalars().all()}
    spawner_pass = _SpawnerPass(run, rows, arrival=arrival, settle=settle)
    for scene_id, spawners in scenes.items():
        for spawner in spawners:
            await spawner_pass.update(scene_id, spawner)
    return spawner_pass.notes
