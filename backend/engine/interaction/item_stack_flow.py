"""Player-facing side of item stacks: amounts in commands and the stack triggers.

``settle_and_notify`` settles the piles (``item_stack_world.py``), then compares the carried
quantities with the ones the stack triggers last saw (``entity_states["__stacks__"]``) and runs
``on_stack_added`` / ``on_stack_removed`` / ``on_stack_empty``. Comparing the result instead of
hooking each path is what makes the triggers fire once and always, no matter who changed the
quantity.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.interaction.item_stack_world import (
    StackWorld,
    pile_entry,
    settle_item_stacks,
)
from backend.engine.rules.item_stacks import (
    QUANTITY_KEY,
    STACK_LEDGER_KEY,
    has_item_stack,
    quantity_label,
    split_amount,
    stack_base_id,
    stack_quantity,
)
from backend.engine.scripting.context import ScriptMessage
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.models.world_entity import WorldEntity

# A trigger may change quantities itself; its changes fire triggers again, up to this often.
MAX_TRIGGER_ROUNDS = 5
_NOTIFYING = "_notifying_item_stacks"


async def split_carried(db: Any, state: Any, avatar: Any, item_id: str, amount: int) -> str:
    """Splits ``amount`` off the carried pile as a second entry; returns the ID to hand on.

    The whole pile (or a single item) keeps its ID. Whatever is not handed on afterwards flows
    back with the next ``settle_item_stacks``.
    """
    world = StackWorld(db, state, avatar)
    await world.load()
    pile = world.piles.get(str(item_id).strip().upper())
    if pile is None or amount < 1 or amount >= world.quantity(pile):
        return str(item_id)
    part = await world.new_pile(
        pile,
        amount,
        current_scene_id=INVENTORY_SCENE_ID,
        is_hidden=False,
        is_in_inventory=True,
    )
    world.set_quantity(pile, world.quantity(pile) - amount)
    avatar.inventory = [*(avatar.inventory or []), pile_entry(part)]
    world.save()
    return part.id


def _carried_match(inventory: Iterable[Any], ref: str) -> dict[str, Any] | None:
    wanted = ref.strip().lower()
    entries = [e for e in inventory if isinstance(e, dict)]
    for field in ("id", "name"):
        for entry in entries:
            if str(entry.get(field) or "").strip().lower() == wanted:
                return entry
    return None


async def resolve_amounts(manager: Any, refs: list[str]) -> tuple[list[str], list[str]]:
    """Turns ``"ARROWS*5"`` / ``"5 arrows"`` into item references: ``(refs, refusals)``.

    The amount is split off the carried stack, so callers go on with a plain item ID. References
    without an amount and items that do not stack stay as they are.
    """
    resolved: list[str] = []
    refusals: list[str] = []
    for ref in refs:
        name, amount = split_amount(ref)
        entry = _carried_match(manager.avatar.inventory or [], name) if amount is not None else None
        if (
            amount is None
            or entry is None
            or _carried_match(manager.avatar.inventory or [], ref)
            or not has_item_stack(entry)
        ):
            resolved.append(ref)
            continue
        quantity = stack_quantity(entry, manager.state.entity_states)
        if amount < 1 or amount > quantity:
            refusals.append(f"You only have {quantity_label(str(entry['name']), quantity)}.")
            continue
        resolved.append(
            await split_carried(manager.db, manager.state, manager.avatar, str(entry["id"]), amount)
        )
    return resolved, refusals


def entry_label(entry: Any, entity_states: Any) -> str:
    """Name of an inventory entry, with its quantity for a stack: ``"5x Arrow"``."""
    if not isinstance(entry, dict):
        return str(entry)
    name = str(entry.get("name") or entry.get("id") or "")
    return quantity_label(name, stack_quantity(entry, entity_states))


def trigger_item(entry: Any, entity_states: Any) -> dict[str, Any]:
    """An item as scripts get it in ``received_items`` & co.: a pile under its base ID."""
    item = dict(entry) if isinstance(entry, dict) else {"id": entry, "name": entry}
    if not has_item_stack(item):
        return item
    return {
        **item,
        "id": stack_base_id(item, entity_states),
        "pile_id": item.get("id"),
        QUANTITY_KEY: stack_quantity(item, entity_states),
    }


def _ledger(state: Any) -> dict[str, int] | None:
    raw = (state.entity_states or {}).get(STACK_LEDGER_KEY)
    return dict(raw) if isinstance(raw, dict) else None


def _store_ledger(state: Any, quantities: dict[str, int]) -> None:
    state.entity_states = {**(state.entity_states or {}), STACK_LEDGER_KEY: quantities}
    flag_modified(state, "entity_states")


def touches_items(changeset: Any) -> bool:
    """Whether a script moved, copied or changed items."""
    return bool(
        changeset.player_new_items
        or changeset.player_removed_item_ids
        or changeset.cloned_entities
        or changeset.entity_movements
        or changeset.entity_updates
    )


async def settle_and_notify(manager: Any) -> list[Any]:
    """Settles the stacks and runs the triggers of every carried stack that changed."""
    notices = await settle_item_stacks(manager.db, manager.state, manager.avatar)
    messages: list[Any] = []
    for notice in notices:
        await manager._save_chat_message("system", notice)
        messages.append(ScriptMessage(notice, role="system"))
    # A trigger's own changes are picked up by the loop that runs it.
    if getattr(manager, _NOTIFYING, False):
        return messages
    setattr(manager, _NOTIFYING, True)
    try:
        for _round in range(MAX_TRIGGER_ROUNDS):
            fired = await _notify_changes(manager)
            if fired is None:
                break
            messages.extend(fired)
    finally:
        setattr(manager, _NOTIFYING, False)
    return messages


async def _notify_changes(manager: Any) -> list[Any] | None:
    """Triggers for the difference to the ledger; ``None`` when nothing changed."""
    world = StackWorld(manager.db, manager.state, manager.avatar)
    if not await world.load():
        return None
    now = world.carried_quantities()
    before = _ledger(manager.state)
    if before is None or before == now:
        if before is None:
            _store_ledger(manager.state, now)
        return None
    # Stored first: a trigger that fails or ends the game must not fire again.
    _store_ledger(manager.state, now)
    messages: list[Any] = []
    for base_id in sorted({*before, *now}):
        old, new = int(before.get(base_id, 0)), now.get(base_id, 0)
        pile = world.piles.get(base_id)
        if old == new or pile is None:
            continue
        messages.extend(await _run_stack_hooks(manager, pile, old, new))
    return messages


async def _run_stack_hooks(manager: Any, pile: WorldEntity, old: int, new: int) -> list[Any]:
    meta = dict(pile.metadata_json or {})
    hooks = ["on_stack_added" if new > old else "on_stack_removed"]
    if new == 0:
        hooks.append("on_stack_empty")
    scope = {
        "item_id": pile.id,
        "quantity": new,
        "old_quantity": old,
        "change": new - old,
        "amount": abs(new - old),
    }
    messages: list[Any] = []
    for hook in hooks:
        code = str(meta.get(f"{hook}_script") or "").strip()
        if code:
            messages.extend(
                await manager._execute_inline_script(code, hook, pile.id, extra_scope=scope)
            )
        text = str(meta.get(f"{hook}_text") or "").strip()
        if text:
            await manager._save_chat_message("system", text)
            messages.append(ScriptMessage(text, role="system"))
    return messages
