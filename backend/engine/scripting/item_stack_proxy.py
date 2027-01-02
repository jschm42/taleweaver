"""Item stacks in scripts: quantities on ``tw.objects`` / ``tw.items``, ``tw.player`` and items.

A stack item is addressed by one ID, whatever pile holds it. Changes go through the
``ItemMover`` into the changeset as plain item moves and quantities; the engine pours piles
that meet into one and runs the stack triggers afterwards
(``interaction/item_stack_flow.py``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.engine.rules.item_stacks import (
    MAX_STACK_QUANTITY,
    QUANTITY_KEY,
    as_quantity,
    has_item_stack,
    item_stack_of,
    stack_quantity,
)
from backend.engine.scripting.item_transfer import ref_id

if TYPE_CHECKING:
    from backend.engine.scripting.context import ObjectProxy, ScriptChangeset
    from backend.engine.scripting.item_ops import ItemMover


def live_quantity(data: dict[str, Any], changeset: ScriptChangeset) -> int:
    """Quantity of one pile including the changes of the running script."""
    pile_id = data.get("id")
    for update in reversed(changeset.entity_updates):
        if update.get("entity_id") == pile_id and QUANTITY_KEY in update:
            return as_quantity(update[QUANTITY_KEY])
    return stack_quantity(data)


def write_quantity(pile_id: str, quantity: int, changeset: ScriptChangeset) -> None:
    changeset.entity_updates.append(
        {"entity_id": pile_id, QUANTITY_KEY: quantity, "is_destroyed": quantity <= 0}
    )


def _amount(raw: Any) -> int:
    return max(0, min(as_quantity(raw), MAX_STACK_QUANTITY))


class ItemStacks:
    """Counts, adds and removes quantities of an item across its piles."""

    def __init__(self, mover: ItemMover) -> None:
        self._mover = mover
        self._changeset = mover._changeset

    def _data(self, item_id: str) -> dict[str, Any]:
        return self._mover._objects._entities[item_id]

    def _base(self, item_id: Any) -> Optional[str]:
        """ID of the item itself, also when ``item_id`` names one of its piles."""
        known = self._mover.item_id(item_id)
        if known is None:
            return None
        return self._mover.item_id(self._data(known).get("cloned_from")) or known

    def _quantity(self, pile_id: str) -> int:
        return live_quantity(self._data(pile_id), self._changeset)

    def _in_scene(self, scene_id: str) -> list[str]:
        mover = self._mover
        objects = mover._objects
        here = str(scene_id or "").strip().lower() in {"", "scene", "current", "here"}
        target = (mover._player_scene() if here else str(scene_id)).strip().upper()
        return [
            eid
            for eid in objects._entities
            if str(objects.get(eid).current_scene_id or "").upper() == target
            and mover.holder_of(eid) is None
        ]

    def _piles(self, base: str, holder: str) -> list[str]:
        mover = self._mover
        if str(holder).strip().lower() in {"player", "protagonist", "inventory"}:
            held = [ref_id(i) for i in mover._player.item_ids]
        elif mover._resolve_holder(holder) is not None:
            held = [ref_id(e) for e in mover._holder_inventory(holder)]
        else:
            held = self._in_scene(holder)
        known = (mover.item_id(i) for i in held)
        return [eid for eid in known if eid and self._base(eid) == base]

    def count(self, item_id: str, holder: str) -> int:
        base = self._base(item_id)
        if base is None:
            return 0
        return sum(self._quantity(pile) for pile in self._piles(base, holder))

    def add(self, item_id: str, amount: int, to: str) -> int:
        base = self._base(item_id)
        wanted = _amount(amount)
        if base is None or not wanted or not has_item_stack(self._data(base)):
            return 0
        piles = self._piles(base, to)
        if piles:
            write_quantity(piles[0], self._quantity(piles[0]) + wanted, self._changeset)
            return wanted
        pile = self._fresh_pile(base)
        if pile is None:
            return 0
        write_quantity(pile, wanted, self._changeset)
        return wanted if self._mover.move(pile, to) else 0

    def _fresh_pile(self, base: str) -> Optional[str]:
        """The item itself while it lies nowhere, otherwise a further pile of it."""
        nowhere = {"", "INVENTORY", "__DESTROYED__"}
        scene = str(self._mover._objects.get(base).current_scene_id or "")
        if scene in nowhere and self._mover.holder_of(base) is None:
            return base
        copy = self._mover.clone(base, "current", hidden=False)
        return copy.id if copy is not None else None

    def remove(self, item_id: str, amount: int, source: str) -> bool:
        base = self._base(item_id)
        wanted = _amount(amount)
        if base is None or not has_item_stack(self._data(base)):
            return False
        if not wanted or self.count(base, source) < wanted:
            return False
        for pile in self._piles(base, source):
            taken = min(wanted, self._quantity(pile))
            rest = self._quantity(pile) - taken
            if rest <= 0:
                self._mover.destroy(pile)
            write_quantity(pile, rest, self._changeset)
            wanted -= taken
            if not wanted:
                break
        return True


class ItemStackMixin:
    """Mixed into ``ObjectProxy``: the quantity of this one pile."""

    _id: str
    _data: dict[str, Any]
    _changeset: ScriptChangeset

    @property
    def is_stackable(self) -> bool:
        return has_item_stack(self._data)

    @property
    def quantity(self) -> int:
        """How many this pile holds; 1 for an item that does not stack."""
        return live_quantity(self._data, self._changeset)

    @quantity.setter
    def quantity(self, value: int) -> None:
        self.set_quantity(value)

    @property
    def max_quantity(self) -> int:
        """The most the protagonist can carry, 0 without a limit."""
        stack = item_stack_of(self._data)
        return int(stack["max"]) if stack else 0

    def set_quantity(self, value: int) -> int:
        """Sets what this pile holds (0 uses it up); returns the new quantity."""
        if not self.is_stackable:
            return self.quantity
        quantity = _amount(value)
        write_quantity(self._id, quantity, self._changeset)
        return quantity


class ItemStackManagerMixin:
    """Mixed into ``ObjectManagerProxy``: quantities of an item by its one ID.

    ``holder``, ``to`` and ``source`` are ``"player"``, an NPC, a container, a scene ID or
    ``"current"``.
    """

    if TYPE_CHECKING:

        def get(self, entity_id: str) -> ObjectProxy: ...

        def _require_mover(self) -> ItemMover: ...

    def quantity(self, item_id: str, holder: str = "player") -> int:
        """How many of an item are held there; items that do not stack count as 1 each."""
        return ItemStacks(self._require_mover()).count(item_id, holder)

    def add_quantity(self, item_id: str, amount: int = 1, to: str = "player") -> int:
        """Creates ``amount`` more of a stack item there; returns how many were added."""
        return ItemStacks(self._require_mover()).add(item_id, amount, to)

    def remove_quantity(self, item_id: str, amount: int = 1, source: str = "player") -> bool:
        """Uses up ``amount``; False (and nothing changes) when there are fewer."""
        return ItemStacks(self._require_mover()).remove(item_id, amount, source)

    def move_quantity(
        self, item_id: str, amount: int, to: str = "player", source: str = "player"
    ) -> bool:
        """Moves ``amount`` from ``source`` to ``to``; False when there are fewer."""
        stacks = ItemStacks(self._require_mover())
        return stacks.remove(item_id, amount, source) and stacks.add(item_id, amount, to) > 0


class PlayerStackMixin:
    """``tw.player.quantity``: how many of an item the protagonist carries."""

    _mover: Optional[ItemMover] = None

    def quantity(self, item_id: str) -> int:
        return ItemStacks(self._mover).count(item_id, "player") if self._mover else 0
