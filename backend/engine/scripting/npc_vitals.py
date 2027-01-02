"""NPC vitals in scripts: mana / stamina, ``heal`` / ``damage`` and ``consume``.

``npc.consume("HEALING_POTION")`` lets an NPC use a consumable it carries: the item is destroyed
and its HP / Mana / Stamina effects and status-effect triggers apply to the NPC, capped at the
NPC's maximum. HP reaching 0 defeats the NPC.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Optional

from backend.engine.rules.consumable_pipeline import resolve_consumable_effects
from backend.engine.rules.rule_engine import RESOURCE_CAP
from backend.engine.rules.status_effect_runtime import status_effect_script_scope


class NPCVitalsMixin:
    """``.mana``, ``.stamina``, ``modify_*``, ``heal()``, ``damage()`` and ``consume()``."""

    _id: str
    _data: dict[str, Any]
    _changeset: Any
    _entity_mgr: Any
    hp: int
    is_defeated: bool
    kill: Callable[..., None]
    modify_hp: Callable[[int], None]
    contains: Callable[[str], bool]
    inventory: list[Any]
    _item_mover: Callable[[], Any]

    def _resource(self, name: str) -> int:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and name in upd:
                return int(upd[name] or 0)
        return int(self._data.get(name) or 0)

    def _cap(self, resource: str) -> int:
        return int(self._data.get(f"max_{resource}") or 0) or RESOURCE_CAP

    @property
    def mana(self) -> int:
        return self._resource("mana")

    @property
    def stamina(self) -> int:
        return self._resource("stamina")

    def _apply_delta(self, resource: str, delta: int) -> int:
        current = self.hp if resource == "hp" else self._resource(resource)
        new_value = max(0, min(self._cap(resource), current + int(delta)))
        self._changeset.entity_updates.append({"entity_id": self._id, resource: new_value})
        if resource == "hp" and new_value == 0 and not self.is_defeated:
            self.kill()
        return new_value

    def modify_mana(self, delta: int) -> int:
        """Adjusts NPC mana, clamped to ``0..max_mana``; returns the new value."""
        return self._apply_delta("mana", delta)

    def modify_stamina(self, delta: int) -> int:
        """Adjusts NPC stamina, clamped to ``0..max_stamina``; returns the new value."""
        return self._apply_delta("stamina", delta)

    def heal(self, amount: int) -> None:
        """Restores HP, up to the NPC's maximum."""
        self._apply_delta("hp", abs(int(amount)))

    def damage(self, amount: int) -> None:
        """Deals damage; HP reaching 0 defeats the NPC."""
        self.modify_hp(-abs(int(amount)))

    def _consumable(self, item_id: str) -> Optional[dict[str, Any]]:
        if not self.contains(item_id):
            return None
        target = str(item_id).strip().upper()
        entry = next(
            (
                e
                for e in self.inventory
                if isinstance(e, dict) and str(e.get("id", "")).upper() == target
            ),
            {},
        )
        world = self._entity_mgr.item_data(item_id) if self._entity_mgr else None
        item = {**(world or {}), **entry}
        if str(item.get("item_type") or "").upper() != "CONSUMABLE":
            return None
        return item

    def _queue_consume_hooks(
        self,
        result: dict[str, Any],
        item: dict[str, Any],
        catalog: dict[str, dict[str, Any]],
        elapsed: int,
    ) -> None:
        for cure_script, cure_entry in result.get("cured_scripts") or []:
            self._changeset.pending_status_hooks.append(
                {
                    "code": cure_script,
                    "name": f"status:{cure_entry['effect_id']}:on_cure",
                    "extra": {
                        "effect": status_effect_script_scope(cure_entry, catalog, elapsed),
                        "npc_id": self._id,
                    },
                }
            )
        for info in result.get("applied_infos") or []:
            defn = info.get("definition")
            stacks_added = int(info.get("stacks_added", 0) or 0)
            script = (
                str(defn.get("on_apply_script") or "").strip() if isinstance(defn, dict) else ""
            )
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
        on_consume_script = str(result.get("on_consume_script") or "").strip()
        if on_consume_script:
            item_name = str(item.get("id") or item.get("name") or "item")
            self._changeset.pending_status_hooks.append(
                {
                    "code": on_consume_script,
                    "name": f"consumable:{item_name}:on_consume",
                    "extra": {"item": item, "npc_id": self._id},
                }
            )

    def consume(self, item_id: str) -> Optional[dict[str, int]]:
        """Uses a consumable this NPC carries; returns its effects, or None if nothing happened."""
        mover = self._item_mover()
        item = self._consumable(item_id) if mover else None
        if item is None or mover is None:
            return None

        catalog = getattr(self._entity_mgr, "_status_catalog", None) or {}
        elapsed = int(getattr(self._entity_mgr, "_elapsed_ticks", 0) or 0)
        raw_status = (
            self._npc_raw_effects()
            if hasattr(self, "_npc_raw_effects")
            else list(self._data.get("status_effects") or [])
        )
        npc_state: dict[str, Any] = {
            "hp": self.hp,
            "mana": self.mana,
            "stamina": self.stamina,
            "max_hp": self._data.get("max_hp"),
            "max_mana": self._data.get("max_mana"),
            "max_stamina": self._data.get("max_stamina"),
            "status_effects": list(raw_status),
        }
        before_vitals = {
            "hp": npc_state["hp"],
            "mana": npc_state["mana"],
            "stamina": npc_state["stamina"],
        }
        result = resolve_consumable_effects(npc_state, item, catalog=catalog, elapsed_ticks=elapsed)
        pile = mover._objects.get(item_id)
        if pile.quantity > 1:
            pile.set_quantity(pile.quantity - 1)
        else:
            mover.destroy(item_id)

        update: dict[str, Any] = {"entity_id": self._id}
        for key in ("hp", "mana", "stamina"):
            if npc_state[key] != before_vitals[key]:
                update[key] = npc_state[key]
        if result["status_changed"]:
            update["status_effects"] = npc_state["status_effects"]
        if len(update) > 1:
            self._changeset.entity_updates.append(update)
        if npc_state["hp"] <= 0 and not self.is_defeated:
            self.kill()
        if result.get("on_consume_text"):
            self._changeset.system_messages.append(str(result["on_consume_text"]))
        self._queue_consume_hooks(result, item, catalog, elapsed)
        return dict(result["deltas"])


class NPCVitalsManagerMixin:
    """``tw.npcs.consume`` / ``modify_*`` / status-effect shortcuts."""

    get: Callable[[str], Any]

    def consume(self, npc_id: str, item_id: str) -> Optional[dict[str, int]]:
        res = self.get(npc_id).consume(item_id)
        return dict(res) if isinstance(res, dict) else None

    def modify_mana(self, npc_id: str, delta: int) -> int:
        return int(self.get(npc_id).modify_mana(delta))

    def modify_stamina(self, npc_id: str, delta: int) -> int:
        return int(self.get(npc_id).modify_stamina(delta))

    def has_status_effect(self, npc_id: str, effect_id: str) -> bool:
        return bool(self.get(npc_id).has_status_effect(effect_id))

    def add_status_effect(
        self,
        npc_id: str,
        effect_id_or_name: str,
        *,
        duration_ticks: Optional[int] = None,
        tick_interval_ticks: Optional[int] = None,
        stacks: int = 1,
        source_id: str = "script",
    ) -> bool:
        return bool(
            self.get(npc_id).add_status_effect(
                effect_id_or_name,
                duration_ticks=duration_ticks,
                tick_interval_ticks=tick_interval_ticks,
                stacks=stacks,
                source_id=source_id,
            )
        )

    def remove_status_effect(self, npc_id: str, effect_id: str) -> bool:
        return bool(self.get(npc_id).remove_status_effect(effect_id))

    def cure_status_effect(self, npc_id: str, effect_id: str) -> bool:
        return bool(self.get(npc_id).cure_status_effect(effect_id))

    def clear_status_effects(
        self,
        npc_id: str,
        category: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> int:
        return int(self.get(npc_id).clear_status_effects(category=category, tag=tag))
