"""Keeps the piles of item stacks consistent in a running session (``rules/item_stacks.py``).

Every path that hands the protagonist an item (pickup, loot, containers, scripts, the Game
Master) simply adds a pile. ``settle_item_stacks`` then brings the session back to its
invariant: the protagonist carries one pile per stack item, under the item's base ID. Piles
that meet in one container, NPC inventory or scene are merged as well, empty piles disappear.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import String, cast, select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.interaction.script_item_apply import clone_row
from backend.engine.rules.item_payload import entity_to_item_dict
from backend.engine.rules.item_stacks import (
    ITEM_STACK_KEY,
    QUANTITY_KEY,
    has_item_stack,
    item_stack_of,
    stack_base_id,
    stack_quantity,
)
from backend.engine.scripting.item_ops import DESTROYED_SCENE_ID, INVENTORY_SCENE_ID
from backend.engine.scripting.item_transfer import ref_id
from backend.models.world_entity import WorldEntity

MAX_ID_LENGTH = 50
_NO_SCENE = ("", INVENTORY_SCENE_ID, DESTROYED_SCENE_ID)


class StackWorld:
    """The session's piles and holders, with every change written to row and session state."""

    def __init__(self, db: Any, state: Any, avatar: Any) -> None:
        self.db = db
        self.state = state
        self.avatar = avatar
        self.states: dict[str, Any] = dict(state.entity_states or {})
        self.piles: dict[str, WorldEntity] = {}
        self._holders: list[WorldEntity] | None = None
        self._taken_ids: set[str] | None = None
        self.changed = False

    async def load(self) -> bool:
        """Loads the piles; False when this session has no stack items."""
        res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.state.session_id,
                WorldEntity.entity_type == "OBJECT",
                cast(WorldEntity.metadata_json, String).contains(f'"{ITEM_STACK_KEY}"'),
            )
        )
        self.piles = {str(e.id).upper(): e for e in res.scalars().all() if has_item_stack(e)}
        return bool(self.piles)

    def save(self) -> None:
        if not self.changed:
            return
        self.state.entity_states = self.states
        flag_modified(self.state, "entity_states")

    # --- reading ---------------------------------------------------------------------------

    def base_of(self, pile: WorldEntity) -> str:
        return stack_base_id(pile, self.states)

    def quantity(self, pile: WorldEntity) -> int:
        return stack_quantity(pile, self.states)

    def value(self, entity: WorldEntity, field: str) -> Any:
        override = self.states.get(entity.id)
        if isinstance(override, dict) and field in override:
            return override[field]
        return getattr(entity, field)

    def scene_of(self, pile: WorldEntity) -> str:
        return str(self.value(pile, "current_scene_id") or "")

    def lies_in_scene(self, pile: WorldEntity) -> bool:
        """False for carried piles and for what was carried and is gone."""
        return self.scene_of(pile) not in _NO_SCENE and not self.value(pile, "is_in_inventory")

    def is_locked(self, pile: WorldEntity) -> bool:
        override = self.states.get(pile.id)
        if isinstance(override, dict) and "locked" in override:
            return bool(override["locked"])
        return bool((pile.metadata_json or {}).get("locked"))

    def carried(self) -> list[WorldEntity]:
        """The piles the protagonist carries, in inventory order, each once."""
        found = (self.piles.get(ref_id(e)) for e in self.avatar.inventory or [])
        return list(dict.fromkeys(pile for pile in found if pile is not None))

    def carried_quantities(self) -> dict[str, int]:
        return {self.base_of(pile): self.quantity(pile) for pile in self.carried()}

    async def holders(self) -> list[WorldEntity]:
        """NPCs and containers of the session."""
        if self._holders is None:
            res = await self.db.execute(
                select(WorldEntity).where(
                    WorldEntity.session_id == self.state.session_id,
                    (WorldEntity.entity_type == "NPC")
                    | WorldEntity.item_type.in_(("CONTAINER", "CONTAINER_SWITCH")),
                )
            )
            self._holders = list(res.scalars().all())
        return self._holders

    def contents(self, holder: WorldEntity) -> list[Any]:
        return list(self.value(holder, "inventory") or [])

    async def holder_of(self, pile: WorldEntity) -> WorldEntity | None:
        target = pile.id.upper()
        for holder in await self.holders():
            if any(ref_id(e) == target for e in self.contents(holder)):
                return holder
        return None

    # --- writing ---------------------------------------------------------------------------

    def update(self, entity: WorldEntity, **fields: Any) -> None:
        self.states[entity.id] = {**(self.states.get(entity.id) or {}), **fields}
        for name in ("current_scene_id", "is_hidden", "is_in_inventory", "inventory"):
            if name in fields:
                setattr(entity, name, fields[name])
        self.changed = True

    def set_quantity(self, pile: WorldEntity, quantity: int) -> None:
        if self.quantity(pile) != quantity:
            self.update(pile, **{QUANTITY_KEY: quantity})

    def retire(self, pile: WorldEntity) -> None:
        """The pile is used up or went into another one."""
        self.update(
            pile,
            quantity=0,
            current_scene_id=DESTROYED_SCENE_ID,
            is_hidden=True,
            is_in_inventory=False,
            is_destroyed=True,
        )

    def set_contents(self, holder: WorldEntity, entries: list[Any]) -> None:
        self.update(holder, inventory=entries)

    async def free_id(self, base: str) -> str:
        if self._taken_ids is None:
            res = await self.db.execute(
                select(WorldEntity.id).where(WorldEntity.session_id == self.state.session_id)
            )
            self._taken_ids = {str(row.id).upper() for row in res.all() if row.id}
        number = 1
        while f"{base[: MAX_ID_LENGTH - 6]}_{number}".upper() in self._taken_ids:
            number += 1
        new_id = f"{base[: MAX_ID_LENGTH - 6]}_{number}"
        self._taken_ids.add(new_id.upper())
        return new_id

    async def new_pile(
        self, source: WorldEntity, quantity: int, pile_id: str = "", **placement: Any
    ) -> WorldEntity:
        """A further pile of ``source``'s item; lies where ``source`` is unless told otherwise."""
        base = self.piles.get(self.base_of(source), source)
        place = {
            "current_scene_id": self.scene_of(source),
            "is_hidden": bool(self.value(source, "is_hidden")),
            "is_in_inventory": False,
            **placement,
        }
        new_id = pile_id or await self.free_id(base.id)
        row = clone_row(source, {"new_id": new_id, **place})
        self.db.add(row)
        await self.db.flush()
        self.piles[new_id.upper()] = row
        inherited = self.states.get(source.id) or {}
        self.states[new_id] = {k: v for k, v in inherited.items() if k != "is_destroyed"}
        self.update(row, **place, quantity=quantity, cloned_from=base.id)
        return row


def pile_entry(pile: WorldEntity) -> dict[str, Any]:
    return entity_to_item_dict(pile)


async def _vacate(world: StackWorld, base: WorldEntity) -> None:
    """Frees the base ID for the protagonist: what lies under it elsewhere gets its own ID."""
    holder = await world.holder_of(base)
    if not (holder or world.lies_in_scene(base)) or world.quantity(base) <= 0:
        return
    moved = await world.new_pile(base, world.quantity(base))
    if holder is not None:
        entries = [
            pile_entry(moved) if ref_id(e) == base.id.upper() else e for e in world.contents(holder)
        ]
        world.set_contents(holder, entries)


async def _leave_surplus(world: StackWorld, pile: WorldEntity, limit: int) -> str:
    surplus = world.quantity(pile) - limit
    world.set_quantity(pile, limit)
    await world.new_pile(
        pile, surplus, current_scene_id=world.state.current_scene_id, is_hidden=False
    )
    return f"You can only carry {limit} {pile.name}. {surplus} stay here."


async def _settle_carried(world: StackWorld) -> list[str]:
    """One pile per stack item in the inventory, under the base ID; returns notices."""
    by_base: dict[str, list[WorldEntity]] = {}
    for pile in world.carried():
        by_base.setdefault(world.base_of(pile), []).append(pile)

    notices: list[str] = []
    for base_id, piles in by_base.items():
        keeper = world.piles.get(base_id, piles[0])
        total = sum(world.quantity(pile) for pile in piles)
        if piles != [keeper]:
            if keeper not in piles:
                await _vacate(world, keeper)
            _merge_entries(world, keeper, piles)
            world.set_quantity(keeper, total)
        if piles != [keeper] or world.scene_of(keeper) != INVENTORY_SCENE_ID:
            world.update(
                keeper,
                current_scene_id=INVENTORY_SCENE_ID,
                is_hidden=False,
                is_in_inventory=True,
                is_destroyed=False,
            )
        if total <= 0:
            _drop_entries(world, {keeper.id.upper()})
            world.retire(keeper)
            continue
        limit = int((item_stack_of(keeper) or {}).get("max") or 0)
        if limit and total > limit:
            notices.append(await _leave_surplus(world, keeper, limit))
    return notices


def _merge_entries(world: StackWorld, keeper: WorldEntity, piles: list[WorldEntity]) -> None:
    """Replaces the entries of ``piles`` with a single one for ``keeper``, at the first place."""
    ids = {pile.id.upper() for pile in piles}
    entries: list[Any] = []
    placed = False
    for entry in world.avatar.inventory or []:
        if ref_id(entry) not in ids:
            entries.append(entry)
            continue
        if not placed:
            entries.append(pile_entry(keeper))
            placed = True
    world.avatar.inventory = entries
    for pile in piles:
        if pile is not keeper:
            world.retire(pile)


def _drop_entries(world: StackWorld, ids: set[str]) -> None:
    world.avatar.inventory = [e for e in world.avatar.inventory or [] if ref_id(e) not in ids]


def _pour_together(world: StackWorld, piles: Iterable[WorldEntity]) -> set[str]:
    """Merges piles of one item that lie together; returns the IDs that are gone."""
    gone: set[str] = set()
    keepers: dict[str, WorldEntity] = {}
    for pile in piles:
        base = world.base_of(pile)
        quantity = world.quantity(pile)
        keeper = keepers.setdefault(base, pile)
        if quantity > 0 and keeper is pile:
            continue
        if keeper is pile:
            keepers.pop(base)
        else:
            world.set_quantity(keeper, world.quantity(keeper) + quantity)
        world.retire(pile)
        gone.add(pile.id.upper())
    return gone


async def _settle_elsewhere(world: StackWorld) -> None:
    """Piles of one item in the same container, NPC inventory or scene become one."""
    held: set[str] = {pile.id.upper() for pile in world.carried()}
    for holder in await world.holders():
        entries = world.contents(holder)
        piles = [p for e in entries if (p := world.piles.get(ref_id(e))) and not world.is_locked(p)]
        held.update(ref_id(e) for e in entries)
        gone = _pour_together(world, dict.fromkeys(piles))
        if gone:
            world.set_contents(holder, [e for e in entries if ref_id(e) not in gone])

    in_scene: dict[str, list[WorldEntity]] = {}
    for key, pile in list(world.piles.items()):
        scene_id = world.scene_of(pile)
        hidden = bool(world.value(pile, "is_hidden"))
        if key in held or hidden or not world.lies_in_scene(pile) or world.is_locked(pile):
            continue
        in_scene.setdefault(scene_id, []).append(pile)
    for piles in in_scene.values():
        _pour_together(world, piles)


async def settle_item_stacks(db: Any, state: Any, avatar: Any) -> list[str]:
    """Restores the stack invariant of the session; returns notices for the player."""
    world = StackWorld(db, state, avatar)
    if not await world.load():
        return []
    notices = await _settle_carried(world)
    await _settle_elsewhere(world)
    world.save()
    return notices


def use_one_of_stack(state: Any, item: Any) -> bool:
    """Takes one off a carried stack; False when the entry itself has to go (last or single)."""
    quantity = stack_quantity(item, getattr(state, "entity_states", None))
    if not has_item_stack(item) or quantity <= 1:
        return False
    states = dict(state.entity_states or {})
    item_id = str(item["id"])
    states[item_id] = {**(states.get(item_id) or {}), QUANTITY_KEY: quantity - 1}
    state.entity_states = states
    flag_modified(state, "entity_states")
    return True
