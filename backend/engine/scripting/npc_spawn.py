"""Spawning, despawning and respawning NPCs from scripts (``tw.npcs.spawn`` and friends).

``spawn`` puts a fresh copy of an NPC into a scene, ``despawn`` takes an NPC out of the game
and ``respawn`` brings a defeated or despawned one back, at once or after a while. Despawned
copies are reused by the next ``spawn``, so a place that fills up every night does not pile up
NPCs. Calls record ordered ops in ``changeset.npc_pool_ops`` (replayed by every changeset
applier with ``npc_pool.apply_npc_pool_ops``) and are mirrored on the manager's local copy.
Scheduled returns are carried out by ``engine/turn/npc_pool_flow.py``.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.npc_pool import (
    AWAY_SCENE_ID,
    NPC_POOL_STATE_KEY,
    apply_npc_pool_op,
    read_npc_pool,
)
from backend.engine.rules.pool_npc import is_pool_npc

_HERE = {"current", "here", "player"}


class NPCSpawnManagerMixin:
    """``tw.npcs.spawn / spawned / despawn / respawn / cancel_respawn``."""

    mover: Any
    _entities: dict[str, dict[str, Any]]
    _changeset: Any
    _current_player_scene_id: str
    _pool_data: Optional[dict[str, Any]] = None
    _pool_context: Any = None

    def load_npc_pool(self, store: Any, context: Any) -> None:
        self._pool_data = read_npc_pool({NPC_POOL_STATE_KEY: store})
        self._pool_context = context

    def pool_data(self) -> dict[str, Any]:
        if self._pool_data is None:
            self._pool_data = read_npc_pool({})
        return self._pool_data

    # --- helpers ---------------------------------------------------------------------------

    def _pool_op(self, op: str, npc_id: str, **values: Any) -> None:
        entry = {"op": op, "npc_id": npc_id, **values}
        self._changeset.npc_pool_ops.append(entry)
        apply_npc_pool_op(self.pool_data(), entry)

    def _pool_note(self, message: str) -> None:
        debug = getattr(self, "debug", None)
        if callable(debug):
            debug(message)

    def _now(self) -> int:
        time = getattr(self._pool_context, "time", None)
        return int(time.now) if time is not None else 0

    def _ticks(self, value: Any, api: str) -> Optional[int]:
        """A time span as ticks; ``None`` (with a debug note) when it cannot be read."""
        time = getattr(self._pool_context, "time", None)
        ticks = time.parse(value) if time is not None else None
        if ticks is None:
            self._pool_note(f"{api} ignored: '{value}' is not a time span.")
        return ticks

    def _known_id(self, npc_id: Any) -> Optional[str]:
        target = str(npc_id or "").strip().upper()
        return next((eid for eid in self._entities if str(eid).upper() == target), None)

    def _target_scene(self, scene_id: Any) -> str:
        target = str(scene_id or "").strip()
        if target.lower() in _HERE:
            return str(self._changeset.teleport_scene_id or self._current_player_scene_id)
        return target

    def _copies(self, original: str) -> list[Any]:
        return [
            self.get(eid)  # type: ignore[attr-defined]
            for eid, data in self._entities.items()
            if str(data.get("cloned_from") or "").upper() == original.upper()
        ]

    def _original_of(self, npc_id: Any) -> Optional[str]:
        known = self._known_id(npc_id)
        if known is None:
            return None
        return self._known_id(self._entities[known].get("cloned_from")) or known

    # --- spawn and despawn -----------------------------------------------------------------

    def spawned(self, npc_id: str) -> list[Any]:
        """The copies of an NPC that are in the game and not defeated."""
        original = self._original_of(npc_id)
        if original is None:
            return []
        return [npc for npc in self._copies(original) if not (npc.is_defeated or npc.is_despawned)]

    def _on_cooldown(self, original: str, cooldown: Any) -> bool:
        if cooldown is None:
            return False
        ticks = self._ticks(cooldown, "npcs.spawn(cooldown=...)")
        last = self.pool_data()["spawned_at"].get(original)
        return ticks is not None and last is not None and self._now() - int(last) < ticks

    def spawn(
        self,
        npc_id: str,
        scene_id: str = "current",
        position: str = "",
        *,
        limit: int = 0,
        cooldown: Any = None,
    ) -> Any:
        """Puts a fresh, visible copy of an NPC into a scene; returns its proxy or None.

        ``limit``: no new copy while this many are alive (0 = no limit). ``cooldown``: time that
        has to pass since the last spawn of this NPC (``"1d"``, ``"2u"``, ticks).
        """
        original = self._original_of(npc_id)
        if original is None or self.mover is None:
            return None
        if limit and len(self.spawned(original)) >= int(limit):
            return None
        if self._on_cooldown(original, cooldown):
            return None
        target = self._target_scene(scene_id or "current")
        npc = next((copy for copy in self._copies(original) if copy.is_despawned), None)
        if npc is not None:
            self._bring_back(npc, target, position, as_new=True)
        else:
            npc = self.mover.clone_npc(original, target, False)
        if npc is None:
            return None
        npc.set_attribute("spatial_position", str(position or "") or None)
        self._pool_op("spawned", original, at=self._now())
        return npc

    def despawn(self, npc_id: str) -> bool:
        """Takes an NPC out of the game until it is respawned; False for an unknown ID."""
        known = self._known_id(npc_id)
        if known is None:
            return False
        npc = self.get(known)  # type: ignore[attr-defined]
        if npc.is_despawned:
            return True
        self._pool_op("down", known, at=self._now(), scene_id=npc.current_scene_id)
        self._put(known, AWAY_SCENE_ID, None, is_hidden=True)
        return True

    # --- respawn ---------------------------------------------------------------------------

    def _put(self, npc_id: str, scene_id: str, position: Any, **values: Any) -> None:
        self._changeset.entity_movements.append(
            {"entity_id": npc_id, "to_scene_id": scene_id, "to_spatial_position": position or ""}
        )
        self._changeset.entity_updates.append(
            {
                "entity_id": npc_id,
                "current_scene_id": scene_id,
                "spatial_position": position or None,
                **values,
            }
        )

    def _bring_back(self, npc: Any, scene_id: str, position: Any, **op: Any) -> None:
        self._pool_op("back", npc.id, **op)
        max_hp = npc._data.get("max_hp") or npc._data.get("hp") or 0
        fresh: dict[str, Any] = {"hp": max_hp, "is_defeated": False, "is_hidden": False}
        self._put(npc.id, scene_id, position, **fresh, status_effects=[])

    def respawn(
        self, npc_id: str, scene_id: Optional[str] = None, position: str = "", *, after: Any = None
    ) -> bool:
        """Brings a defeated or despawned NPC back with full HP; True when it is back now.

        ``after``: the time it stays away, counted from its defeat or despawn. Until then the
        return is scheduled and the engine carries it out. Without ``scene_id`` it comes back
        where it went down (an NPC with a daily routine: where its routine puts it).
        """
        known = self._known_id(npc_id)
        npc = self.get(known) if known else None  # type: ignore[attr-defined]
        if npc is not None and is_pool_npc(npc._data.get("metadata_json")):
            self._pool_note(f"npcs.respawn ignored: {known} is a pool NPC, use npcs.spawn.")
            return False
        if known is None or not (npc.is_defeated or npc.is_despawned):
            self._pool_note(f"npcs.respawn ignored: {npc_id} is neither defeated nor despawned.")
            return False
        now = self._now()
        if known not in self.pool_data()["down"]:
            self._pool_op("down", known, at=now, scene_id=npc.current_scene_id)
        down = self.pool_data()["down"][known]
        target = self._target_scene(scene_id)
        wait = 0 if after is None else self._ticks(after, "npcs.respawn(after=...)")
        if wait is None:
            return False
        due = int(down["at"]) + wait
        if due > now:
            self._pool_op("schedule", known, due=due, scene_id=target, position=position)
            return False
        place = target or down["scene_id"] or npc.current_scene_id
        self._bring_back(npc, place, position, rejoin_routine=not target)
        return True

    def cancel_respawn(self, npc_id: str) -> bool:
        """Calls off a scheduled return; False when none was scheduled."""
        known = self._known_id(npc_id)
        if known is None or known not in self.pool_data()["pending"]:
            return False
        self._pool_op("cancel", known)
        return True


class NPCSpawnMixin:
    """``despawn()``, ``respawn()``, ``is_despawned`` and ``down_for`` on ``NPCProxy``."""

    _id: str
    _entity_mgr: Any
    current_scene_id: str

    @property
    def is_despawned(self) -> bool:
        """True while the NPC is out of the game (``despawn``)."""
        return self.current_scene_id == AWAY_SCENE_ID

    @property
    def down_for(self) -> Optional[int]:
        """Elapsed time since the NPC was defeated or despawned; None while it is around."""
        manager = self._entity_mgr
        if not isinstance(manager, NPCSpawnManagerMixin):
            return None
        record = manager.pool_data()["down"].get(self._id)
        return None if record is None else max(0, manager._now() - int(record["at"]))

    def despawn(self) -> bool:
        manager = self._entity_mgr
        return isinstance(manager, NPCSpawnManagerMixin) and manager.despawn(self._id)

    def respawn(
        self, scene_id: Optional[str] = None, position: str = "", *, after: Any = None
    ) -> bool:
        manager = self._entity_mgr
        if not isinstance(manager, NPCSpawnManagerMixin):
            return False
        return manager.respawn(self._id, scene_id, position, after=after)
