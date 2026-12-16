"""Status-effect mixins for ``PlayerProxy`` (``tw.player``) and ``NPCProxy`` (``tw.npcs``)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from backend.engine.rules.status_effect_runtime import (
    apply_resource_deltas,
    apply_status_effect,
    normalize_active_entry,
    status_effect_script_scope,
)
from backend.engine.rules.status_effect_runtime import (
    clear_status_effects as clear_status_effect_entries,
)
from backend.engine.rules.status_effect_runtime import (
    has_status_effect as check_status_effect,
)
from backend.engine.rules.status_effect_runtime import (
    remove_status_effect as remove_status_effect_entry,
)


def _replay_player_status_ops(
    initial_effects: list[Any],
    ops: list[dict[str, Any]],
    catalog: dict[str, dict[str, Any]],
    elapsed_ticks: int,
) -> list[Any]:
    cur = deepcopy(initial_effects)
    for op in ops:
        kind = op.get("op")
        if kind == "add":
            cur, _ = apply_status_effect(
                cur,
                op.get("effect_id"),
                catalog=catalog,
                elapsed_ticks=elapsed_ticks,
                duration_ticks=op.get("duration_ticks"),
                tick_interval_ticks=op.get("tick_interval_ticks"),
                stacks=int(op.get("stacks") or 1),
                source_id=str(op.get("source_id") or "script"),
            )
        elif kind == "remove":
            cur, _, _ = remove_status_effect_entry(
                cur, op.get("effect_id"), catalog=catalog, elapsed_ticks=elapsed_ticks
            )
        elif kind == "clear":
            cur, _ = clear_status_effect_entries(
                cur,
                catalog=catalog,
                category=op.get("category"),
                tag=op.get("tag"),
                elapsed_ticks=elapsed_ticks,
            )
    return cur


class PlayerStatusMixin:
    """Status-effect read/write API for ``tw.player``."""

    _avatar: dict[str, Any]
    _changeset: Any
    _status_catalog: Optional[dict[str, dict[str, Any]]]
    _elapsed_ticks: int

    def _catalog(self) -> dict[str, dict[str, Any]]:
        return self._status_catalog or {}

    def _elapsed(self) -> int:
        return int(getattr(self, "_elapsed_ticks", 0) or 0)

    def _live_status_list(self) -> list[Any]:
        initial = list(self._avatar.get("status_effects") or [])
        ops = getattr(self._changeset, "player_status_effect_ops", None) or []
        if ops:
            return _replay_player_status_ops(initial, ops, self._catalog(), self._elapsed())
        # Legacy compatibility if something wrote player_status_effects_add/remove directly
        cur = deepcopy(initial)
        for add in self._changeset.player_status_effects_add:
            cur, _ = apply_status_effect(
                cur, add, catalog=self._catalog(), elapsed_ticks=self._elapsed()
            )
        for rem in self._changeset.player_status_effects_remove:
            cur, _, _ = remove_status_effect_entry(
                cur, rem, catalog=self._catalog(), elapsed_ticks=self._elapsed()
            )
        return cur

    @property
    def status_effects(self) -> list[dict[str, Any]]:
        """Read-only copy of active status-effect objects."""
        catalog = self._catalog()
        elapsed = self._elapsed()
        out: list[dict[str, Any]] = []
        for raw in self._live_status_list():
            norm = normalize_active_entry(raw, elapsed, catalog)
            if norm is not None:
                out.append(status_effect_script_scope(norm, catalog, elapsed))
        return out

    def has_status_effect(self, effect_id: str) -> bool:
        return check_status_effect(self._live_status_list(), effect_id, self._catalog())

    def add_status_effect(
        self,
        effect_id_or_name: str,
        *,
        duration_ticks: Optional[int] = None,
        tick_interval_ticks: Optional[int] = None,
        stacks: int = 1,
        source_id: str = "script",
    ) -> bool:
        _, info = apply_status_effect(
            self._live_status_list(),
            effect_id_or_name,
            catalog=self._catalog(),
            elapsed_ticks=self._elapsed(),
            duration_ticks=duration_ticks,
            tick_interval_ticks=tick_interval_ticks,
            stacks=stacks,
            source_id=source_id,
        )
        if not info.get("applied"):
            return False
        self._changeset.player_status_effect_ops.append(
            {
                "op": "add",
                "effect_id": effect_id_or_name,
                "duration_ticks": duration_ticks,
                "tick_interval_ticks": tick_interval_ticks,
                "stacks": int(stacks or 1),
                "source_id": str(source_id or "script"),
            }
        )
        if effect_id_or_name not in self._changeset.player_status_effects_add:
            self._changeset.player_status_effects_add.append(effect_id_or_name)
        return True

    def remove_status_effect(self, effect_id: str) -> bool:
        _, removed, _ = remove_status_effect_entry(
            self._live_status_list(),
            effect_id,
            catalog=self._catalog(),
            elapsed_ticks=self._elapsed(),
        )
        self._changeset.player_status_effect_ops.append({"op": "remove", "effect_id": effect_id})
        if effect_id not in self._changeset.player_status_effects_remove:
            self._changeset.player_status_effects_remove.append(effect_id)
        return removed is not None

    def cure_status_effect(self, effect_id: str) -> bool:
        """Alias for ``remove_status_effect``."""
        return self.remove_status_effect(effect_id)

    def clear_status_effects(
        self,
        category: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> int:
        _, removed = clear_status_effect_entries(
            self._live_status_list(),
            catalog=self._catalog(),
            category=category,
            tag=tag,
            elapsed_ticks=self._elapsed(),
        )
        if not removed:
            return 0
        self._changeset.player_status_effect_ops.append(
            {"op": "clear", "category": category, "tag": tag}
        )
        for entry, _ in removed:
            eid = str(entry.get("effect_id") or "")
            if eid and eid not in self._changeset.player_status_effects_remove:
                self._changeset.player_status_effects_remove.append(eid)
        return len(removed)


class NPCStatusMixin:
    """Status-effect read/write API for ``NPCProxy``."""

    _id: str
    _data: dict[str, Any]
    _changeset: Any
    _entity_mgr: Any

    def _npc_catalog(self) -> dict[str, dict[str, Any]]:
        return getattr(self._entity_mgr, "_status_catalog", None) or {}

    def _npc_elapsed(self) -> int:
        return int(getattr(self._entity_mgr, "_elapsed_ticks", 0) or 0)

    def _npc_raw_effects(self) -> list[Any]:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "status_effects" in upd:
                return list(upd["status_effects"] or [])
        return list(self._data.get("status_effects") or [])

    def _npc_vital_snapshot(self) -> dict[str, Any]:
        snap = {
            "hp": int(getattr(self, "hp", self._data.get("hp", 50)) or 0),
            "mana": int(getattr(self, "mana", self._data.get("mana", 0)) or 0),
            "stamina": int(getattr(self, "stamina", self._data.get("stamina", 0)) or 0),
            "max_hp": self._data.get("max_hp"),
            "max_mana": self._data.get("max_mana"),
            "max_stamina": self._data.get("max_stamina"),
        }
        return snap

    def _write_npc_vital_diffs(self, before: dict[str, Any], after: dict[str, Any]) -> None:
        update: dict[str, Any] = {}
        for key in ("hp", "mana", "stamina"):
            if after[key] != before[key]:
                update[key] = after[key]
        if update:
            self._changeset.entity_updates.append({"entity_id": self._id, **update})
            if update.get("hp") == 0 and not getattr(self, "is_defeated", False):
                self.kill()  # type: ignore[attr-defined]

    @property
    def status_effects(self) -> list[dict[str, Any]]:
        catalog = self._npc_catalog()
        elapsed = self._npc_elapsed()
        out: list[dict[str, Any]] = []
        for raw in self._npc_raw_effects():
            norm = normalize_active_entry(raw, elapsed, catalog)
            if norm is not None:
                out.append(status_effect_script_scope(norm, catalog, elapsed))
        return out

    def has_status_effect(self, effect_id: str) -> bool:
        return check_status_effect(self._npc_raw_effects(), effect_id, self._npc_catalog())

    def add_status_effect(
        self,
        effect_id_or_name: str,
        *,
        duration_ticks: Optional[int] = None,
        tick_interval_ticks: Optional[int] = None,
        stacks: int = 1,
        source_id: str = "script",
    ) -> bool:
        catalog = self._npc_catalog()
        elapsed = self._npc_elapsed()
        updated, info = apply_status_effect(
            self._npc_raw_effects(),
            effect_id_or_name,
            catalog=catalog,
            elapsed_ticks=elapsed,
            duration_ticks=duration_ticks,
            tick_interval_ticks=tick_interval_ticks,
            stacks=stacks,
            source_id=source_id,
        )
        if not info.get("applied"):
            return False
        self._changeset.entity_updates.append({"entity_id": self._id, "status_effects": updated})
        defn = info.get("definition")
        stacks_added = int(info.get("stacks_added", 0) or 0)
        if isinstance(defn, dict):
            if stacks_added > 0 and defn.get("on_apply_effects"):
                before = self._npc_vital_snapshot()
                after = dict(before)
                apply_resource_deltas(after, defn["on_apply_effects"], stacks=stacks_added)
                self._write_npc_vital_diffs(before, after)
            script = str(defn.get("on_apply_script") or "").strip()
            if script and (info.get("is_new") or stacks_added > 0):
                self._changeset.pending_status_hooks.append(
                    {
                        "code": script,
                        "name": f"status:{info['effect_id']}:on_apply",
                        "extra": {
                            "effect": status_effect_script_scope(info["entry"], catalog, elapsed),
                            "npc_id": self._id,
                        },
                    }
                )
        return True

    def remove_status_effect(self, effect_id: str) -> bool:
        catalog = self._npc_catalog()
        elapsed = self._npc_elapsed()
        updated, removed, defn = remove_status_effect_entry(
            self._npc_raw_effects(), effect_id, catalog=catalog, elapsed_ticks=elapsed
        )
        if removed is None:
            return False
        self._changeset.entity_updates.append({"entity_id": self._id, "status_effects": updated})
        script = str(defn.get("on_cure_script") or "").strip() if defn else ""
        if script:
            self._changeset.pending_status_hooks.append(
                {
                    "code": script,
                    "name": f"status:{removed['effect_id']}:on_cure",
                    "extra": {
                        "effect": status_effect_script_scope(removed, catalog, elapsed),
                        "npc_id": self._id,
                    },
                }
            )
        return True

    def cure_status_effect(self, effect_id: str) -> bool:
        """Alias for ``remove_status_effect``."""
        return self.remove_status_effect(effect_id)

    def clear_status_effects(
        self,
        category: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> int:
        catalog = self._npc_catalog()
        elapsed = self._npc_elapsed()
        kept, removed = clear_status_effect_entries(
            self._npc_raw_effects(),
            catalog=catalog,
            category=category,
            tag=tag,
            elapsed_ticks=elapsed,
        )
        if not removed:
            return 0
        self._changeset.entity_updates.append({"entity_id": self._id, "status_effects": kept})
        for entry, defn in removed:
            script = str(defn.get("on_cure_script") or "").strip() if defn else ""
            if script:
                self._changeset.pending_status_hooks.append(
                    {
                        "code": script,
                        "name": f"status:{entry['effect_id']}:on_cure",
                        "extra": {
                            "effect": status_effect_script_scope(entry, catalog, elapsed),
                            "npc_id": self._id,
                        },
                    }
                )
        return len(removed)
