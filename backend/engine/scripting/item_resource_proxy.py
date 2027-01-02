"""Item resource proxies on ``ObjectProxy`` and ``tw.objects`` / ``tw.items`` (#307 Stage 1)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from backend.engine.rules.item_resources import (
    RESOURCE_CURRENT_STATE_KEY,
    effective_resource_view,
    item_resource_of,
    linked_item_id,
    linked_resource_view,
)
from backend.engine.rules.item_stacks import item_stack_of
from backend.engine.scripting.item_stack_proxy import ItemStacks

if TYPE_CHECKING:
    from backend.engine.scripting.context import ObjectProxy, ScriptChangeset
    from backend.engine.scripting.item_ops import ItemMover


class ItemResourceMixin:
    """Mixed into ``ObjectProxy``; exposes live resource inspection, spend, and refill."""

    _id: str
    _data: dict[str, Any]
    _changeset: ScriptChangeset

    if TYPE_CHECKING:

        def _item_mover(self) -> ItemMover | None: ...

    def _linked_view(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """The carried quantity of the stack item this resource spends."""
        mover = self._item_mover()
        known = mover.item_id(linked_item_id(cfg)) if mover else None
        if mover is None or known is None:
            return linked_resource_view(cfg, 0)
        data = mover._objects._entities[known]
        limit = int((item_stack_of(data) or {}).get("max") or 0)
        quantity = ItemStacks(mover).count(known, "player")
        return linked_resource_view(cfg, quantity, str(data.get("name") or ""), limit)

    def _set_linked(self, item_id: str, change: int) -> None:
        mover = self._item_mover()
        if mover is None or not change:
            return
        if change > 0:
            ItemStacks(mover).add(item_id, change, "player")
        else:
            ItemStacks(mover).remove(item_id, -change, "player")

    def _live_resource(self) -> dict[str, Any] | None:
        cfg = item_resource_of(self._data)
        if cfg is None:
            return None
        if linked_item_id(cfg):
            return self._linked_view(cfg)
        current_override: dict[str, Any] | None = None
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and RESOURCE_CURRENT_STATE_KEY in upd:
                current_override = {self._id: upd}
                break
        return effective_resource_view(self._data, current_override)

    @property
    def resource(self) -> dict[str, Any] | None:
        """Live resource dict ``{label, current, max, cost_per_use, empty_message, is_empty}``."""
        view = self._live_resource()
        return dict(view) if view is not None else None

    @property
    def resource_current(self) -> int:
        view = self._live_resource()
        return int(view["current"]) if view is not None else 0

    @resource_current.setter
    def resource_current(self, value: int) -> None:
        self.set_resource(value)

    @property
    def charges(self) -> int:
        """Alias for ``resource_current``."""
        return self.resource_current

    @charges.setter
    def charges(self, value: int) -> None:
        self.set_resource(value)

    @property
    def resource_max(self) -> int:
        view = self._live_resource()
        return int(view["max"]) if view is not None else 0

    @property
    def resource_label(self) -> str:
        view = self._live_resource()
        return str(view["label"]) if view is not None else ""

    @property
    def is_empty(self) -> bool:
        """True when a resource is configured and its current value is 0."""
        view = self._live_resource()
        return bool(view["is_empty"]) if view is not None else False

    def set_resource(self, value: int) -> int:
        """Sets the item's resource level (clamped to ``0..max``) and marks depletion.

        For a resource that is a stack item this changes the quantity the protagonist carries.
        """
        view = self._live_resource()
        if view is None:
            return 0
        previous = int(view["current"])
        new_val = max(0, int(value))
        if view["max"]:
            new_val = min(new_val, int(view["max"]))
        if linked_item_id(view):
            self._set_linked(linked_item_id(view), new_val - previous)
            new_val = self.resource_current
        else:
            self._changeset.entity_updates.append(
                {"entity_id": self._id, RESOURCE_CURRENT_STATE_KEY: new_val}
            )
        if previous > 0 and new_val == 0 and self._id not in self._changeset.depleted_item_ids:
            self._changeset.depleted_item_ids.append(self._id)
        return new_val

    def spend(self, amount: int | None = None) -> bool:
        """Spends ``amount`` (default: ``cost_per_use``); returns ``False`` if insufficient."""
        view = self._live_resource()
        if view is None:
            return False
        cost = int(view["cost_per_use"]) if amount is None else max(0, int(amount))
        if int(view["current"]) < cost:
            return False
        self.set_resource(int(view["current"]) - cost)
        return True

    def refill(self, amount: int | None = None) -> int:
        """Refills to ``max`` (or adds ``amount`` clamped to ``max``); returns new value."""
        view = self._live_resource()
        if view is None:
            return 0
        current = int(view["current"])
        # A stack item without a carry limit has nothing to be filled up to.
        target = (int(view["max"]) or current) if amount is None else current + max(0, int(amount))
        return self.set_resource(target)


class ItemResourceManagerMixin:
    """Mixed into ``ObjectManagerProxy`` (``tw.objects`` / ``tw.items``)."""

    if TYPE_CHECKING:

        def get(self, entity_id: str) -> ObjectProxy: ...

    def spend(self, item_id: str, amount: int | None = None) -> bool:
        """Spends resource units on ``item_id``; returns ``False`` when unavailable."""
        return self.get(item_id).spend(amount)

    def refill(self, item_id: str, amount: int | None = None) -> int:
        """Refills ``item_id`` to max or by ``amount``; returns the new value."""
        return self.get(item_id).refill(amount)

    def is_empty(self, item_id: str) -> bool:
        """True when ``item_id`` has a resource and it is currently at 0."""
        return self.get(item_id).is_empty
