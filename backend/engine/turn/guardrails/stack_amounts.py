"""How many of a stack a turn uses, takes or hands over (``GameEvent.stack_amounts``).

Runs last in the guardrail chain, on the item changes the other guards let through:

* using up or losing some of a carried stack leaves the rest with the player
  (``used_stacks``, applied by ``turn_state_applier``); without an amount it is one,
* dropping some of it splits the stack, so only that part moves into the scene,
* taking some of a pile leaves the rest where it lay; without an amount it is all of it,
* more than the player carries is a rule violation and the change is dropped.

Handovers keep their amount in the event: ``handover_flow`` splits the stack when it runs.
"""

from __future__ import annotations

from typing import Any

from backend.engine.interaction.item_stack_flow import split_carried
from backend.engine.interaction.item_stack_world import StackWorld, pile_entry
from backend.engine.rules.item_stacks import quantity_label
from backend.engine.rules.rule_engine import GameEvent
from backend.models.world_entity import WorldEntity


def reported_amounts(event: Any) -> dict[str, int]:
    """Amounts by upper-case item ID; nonsense values are ignored."""
    return {
        str(entry.item_id).strip().upper(): int(entry.amount)
        for entry in getattr(event, "stack_amounts", None) or []
        if entry.amount >= 1
    }


class StackAmountGuardMixin:
    """Turns reported amounts into exact quantity changes."""

    manager: Any
    db: Any
    state: Any
    avatar: Any

    async def _enforce_stack_amounts(self, event: GameEvent) -> list[str]:
        if not (event.removed_inventory_item_ids or event.given_items or event.new_inventory_items):
            return []
        world = StackWorld(self.db, self.state, self.avatar)
        if not await world.load():
            return []
        amounts = reported_amounts(event)
        carried = {pile.id.upper(): pile for pile in world.carried()}
        _drop_repeated_grants(event, carried)
        await self._leave_rest_behind(world, event, amounts)
        world.save()
        violations = self._keep_possible_handovers(world, event, carried, amounts)
        violations += await self._use_amounts(world, event, carried, amounts)
        return violations

    async def _leave_rest_behind(
        self, world: StackWorld, event: GameEvent, amounts: dict[str, int]
    ) -> None:
        for item in event.new_inventory_items or []:
            pile = world.piles.get(str(item.id or "").strip().upper())
            amount = amounts.get(pile.id.upper()) if pile is not None else None
            if pile is None or amount is None or amount >= world.quantity(pile):
                continue
            holder = await world.holder_of(pile)
            rest = await world.new_pile(pile, world.quantity(pile) - amount)
            world.set_quantity(pile, amount)
            if holder is not None:
                world.set_contents(holder, [*world.contents(holder), pile_entry(rest)])

    def _keep_possible_handovers(
        self,
        world: StackWorld,
        event: GameEvent,
        carried: dict[str, WorldEntity],
        amounts: dict[str, int],
    ) -> list[str]:
        violations: list[str] = []
        kept = []
        for handover in event.given_items or []:
            pile = carried.get(handover.item_id.upper())
            if pile is not None and amounts.get(pile.id.upper(), 1) > world.quantity(pile):
                violations.append(_too_few(world, pile))
                continue
            kept.append(handover)
        if event.given_items:
            event.given_items = kept
        return violations

    async def _use_amounts(
        self,
        world: StackWorld,
        event: GameEvent,
        carried: dict[str, WorldEntity],
        amounts: dict[str, int],
    ) -> list[str]:
        violations: list[str] = []
        removed: list[str] = []
        used: dict[str, int] = {}
        for ref in event.removed_inventory_item_ids or []:
            pile = carried.get(str(ref).strip().upper())
            amount = amounts.get(pile.id.upper(), 1) if pile is not None else 1
            if pile is None or amount == world.quantity(pile):
                removed.append(ref)
            elif amount > world.quantity(pile):
                violations.append(_too_few(world, pile))
                _forget_placement(event, pile.id)
            elif _is_placed(event, pile.id):
                part = await split_carried(self.db, self.state, self.avatar, pile.id, amount)
                _rename_placement(event, pile.id, part)
                removed.append(part)
            else:
                used[pile.id] = amount
        if event.removed_inventory_item_ids:
            event.removed_inventory_item_ids = removed
        event.used_stacks = used or None
        return violations


def _too_few(world: StackWorld, pile: WorldEntity) -> str:
    return f"You only carry {quantity_label(pile.name, world.quantity(pile))}."


def _drop_repeated_grants(event: GameEvent, carried: dict[str, WorldEntity]) -> None:
    """A stack the player already carries cannot be handed out again."""
    if event.new_inventory_items:
        event.new_inventory_items = [
            item
            for item in event.new_inventory_items
            if str(item.id or "").strip().upper() not in carried
        ]


def _is_placed(event: GameEvent, pile_id: str) -> bool:
    """Whether the same event puts the removed item into the world again."""
    spawned = (item.id for item in event.spawned_items or [])
    moved = (move.entity_id for move in event.moved_entities or [])
    return pile_id.upper() in {str(i or "").upper() for i in (*spawned, *moved)}


def _rename_placement(event: GameEvent, pile_id: str, part_id: str) -> None:
    for item in event.spawned_items or []:
        if str(item.id or "").upper() == pile_id.upper():
            item.id = part_id
    for move in event.moved_entities or []:
        if move.entity_id.upper() == pile_id.upper():
            move.entity_id = part_id


def _forget_placement(event: GameEvent, pile_id: str) -> None:
    target = pile_id.upper()
    if event.spawned_items:
        event.spawned_items = [i for i in event.spawned_items if str(i.id or "").upper() != target]
    if event.moved_entities:
        event.moved_entities = [m for m in event.moved_entities if m.entity_id.upper() != target]
