"""Pass 1.5 guardrail enforcing item action guards on Game Master state mutations."""

from __future__ import annotations

import logging
from typing import Any

from backend.engine.features.rules import are_action_guards_enabled
from backend.engine.interaction.action_guard_flow import resolve_item_guards
from backend.engine.rules.action_guards import ACTION_GUARDS_KEY, evaluate_action_guard
from backend.engine.rules.rule_engine import GameEvent
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.engine.turn.guardrails.removals import _find_carried

logger = logging.getLogger(__name__)


def _equipped_map(avatar: Any) -> dict[str, dict[str, Any]]:
    eq = getattr(avatar, "equipment", None)
    if not isinstance(eq, dict):
        return {}
    by_id: dict[str, dict[str, Any]] = {}
    for item in eq.values():
        if isinstance(item, dict) and item.get("id"):
            by_id[str(item["id"]).strip().upper()] = item
    return by_id


def _is_consumable(item: dict[str, Any]) -> bool:
    return str(item.get("item_type") or "").upper() == "CONSUMABLE"


class ActionGuardMixin:
    """Reverts Game Master item changes blocked by an item's action guards."""

    async def _eval_guard(
        self,
        item: Any,
        action: str,
        ctx_box: list[Any],
        item_name: str = "",
    ) -> tuple[bool, str | None]:
        guards = await resolve_item_guards(
            self.db,  # type: ignore[attr-defined]
            self.state.session_id,  # type: ignore[attr-defined]
            item,
        )
        if action not in guards:
            return True, None
        if not ctx_box:
            ctx_box.append(await self.manager._build_script_context())  # type: ignore[attr-defined]
        return evaluate_action_guard(
            {"metadata_json": {ACTION_GUARDS_KEY: guards}},
            action,
            ctx_box[0],
            item_name=item_name,
        )

    async def _guard_given_items(
        self, event: GameEvent, ctx_box: list[Any], violations: list[str]
    ) -> None:
        if not event.given_items:
            return
        kept = []
        for handover in event.given_items:
            item = _find_carried(handover.item_id, self.avatar.inventory)  # type: ignore[attr-defined]
            if item is None:
                kept.append(handover)
                continue
            ok, reason = await self._eval_guard(
                item, "transfer", ctx_box, str(item.get("name") or handover.item_id)
            )
            if ok:
                kept.append(handover)
            else:
                violations.append(reason or f"{handover.item_id} cannot be given away.")
        event.given_items = kept

    async def _guard_new_items(
        self, event: GameEvent, ctx_box: list[Any], violations: list[str]
    ) -> None:
        if not event.new_inventory_items:
            return
        carried = {
            str(i.get("id") or "").upper()
            for i in (self.avatar.inventory or [])  # type: ignore[attr-defined]
            if isinstance(i, dict)
        }
        kept = []
        for item in event.new_inventory_items:
            item_id = str(item.id or "").upper()
            if item_id in carried:
                kept.append(item)
                continue
            ok, reason = await self._eval_guard(
                {"id": item.id, "name": item.name}, "pickup", ctx_box, str(item.name or item.id)
            )
            if ok:
                kept.append(item)
            else:
                violations.append(reason or f"{item.name or item.id} cannot be picked up.")
        event.new_inventory_items = kept

    async def _check_removal_guards(
        self,
        item: dict[str, Any],
        is_equipped: bool,
        ctx_box: list[Any],
    ) -> str | None:
        actions: list[str] = []
        if is_equipped:
            actions.append("unequip")
        if _is_consumable(item):
            actions.append("use")
        actions.append("drop")
        name = str(item.get("name") or item.get("id") or "This item")
        for action in actions:
            ok, reason = await self._eval_guard(item, action, ctx_box, name)
            if not ok:
                return reason or f"{name} cannot be removed right now."
        return None

    async def _guard_removals(
        self,
        event: GameEvent,
        equipped: dict[str, dict[str, Any]],
        ctx_box: list[Any],
        violations: list[str],
    ) -> None:
        if not event.removed_inventory_item_ids:
            return
        kept = []
        for ref in event.removed_inventory_item_ids:
            item = _find_carried(ref, self.avatar.inventory) or equipped.get(str(ref).upper())  # type: ignore[attr-defined]
            if item is None:
                kept.append(ref)
                continue
            item_id = str(item.get("id") or ref).upper()
            reason = await self._check_removal_guards(item, item_id in equipped, ctx_box)
            if reason is None:
                kept.append(ref)
            else:
                violations.append(reason)
        event.removed_inventory_item_ids = kept

    async def _guard_moves(
        self,
        event: GameEvent,
        equipped: dict[str, dict[str, Any]],
        ctx_box: list[Any],
        violations: list[str],
    ) -> None:
        if not event.moved_entities:
            return
        entities = await self._session_entities()  # type: ignore[attr-defined]
        by_id = {e.id.upper(): e for e in entities if e.id}
        kept = []
        for move in event.moved_entities:
            ent = by_id.get(str(move.entity_id or "").upper())
            if ent is None or ent.entity_type != "OBJECT":
                kept.append(move)
                continue
            target = str(move.to_scene_id or "").strip().upper()
            reason = await self._move_guard_reason(ent, target, equipped, ctx_box)
            if reason is None:
                kept.append(move)
            else:
                violations.append(reason)
        event.moved_entities = kept

    async def _move_guard_reason(
        self,
        ent: Any,
        target_scene: str,
        equipped: dict[str, dict[str, Any]],
        ctx_box: list[Any],
    ) -> str | None:
        eid_upper = str(ent.id or "").upper()
        name = str(ent.name or ent.id)
        if target_scene == INVENTORY_SCENE_ID:
            ok, reason = await self._eval_guard(ent, "pickup", ctx_box, name)
            return None if ok else (reason or f"{name} cannot be picked up.")
        is_held = bool(ent.is_in_inventory) or eid_upper in equipped
        if not is_held:
            return None
        actions = (["unequip"] if eid_upper in equipped else []) + ["drop", "transfer"]
        for action in actions:
            ok, reason = await self._eval_guard(ent, action, ctx_box, name)
            if not ok:
                return reason or f"{name} cannot be moved right now."
        return None

    async def _enforce_item_action_guards(self, event: GameEvent) -> list[str]:
        """Reverts Game Master item mutations rejected by an item's action guards."""
        if not are_action_guards_enabled(getattr(self.manager, "adventure", None)):  # type: ignore[attr-defined]
            return []
        ctx_box: list[Any] = []
        violations: list[str] = []
        equipped = _equipped_map(self.avatar)  # type: ignore[attr-defined]
        await self._guard_given_items(event, ctx_box, violations)
        await self._guard_new_items(event, ctx_box, violations)
        await self._guard_removals(event, equipped, ctx_box, violations)
        await self._guard_moves(event, equipped, ctx_box, violations)
        return violations
