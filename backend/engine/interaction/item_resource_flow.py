"""Shared async helpers for checking, spending, and depleting item resources (#307 Stage 1)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.features.rules import are_item_resources_enabled
from backend.engine.interaction.item_stack_flow import settle_and_notify
from backend.engine.rules.item_resources import (
    ITEM_RESOURCE_KEY,
    RESOURCE_CURRENT_STATE_KEY,
    effective_resource_view,
    empty_resource_message,
    item_resource_of,
    linked_item_id,
)
from backend.engine.rules.item_stacks import (
    QUANTITY_KEY,
    has_item_stack,
    stack_base_id,
    stack_quantity,
)
from backend.engine.scripting.context import ScriptMessage
from backend.engine.turn.status_effect_flow import _maybe_save_system, _run_lifecycle_script
from backend.models.world_entity import WorldEntity

_DEPLETED_GUARD_ATTR = "_running_depleted_ids"


def _item_id(item: Any) -> str:
    raw = item.get("id") if isinstance(item, Mapping) else getattr(item, "id", "")
    return str(raw or "").strip()


def _item_name(item: Any) -> str:
    raw = item.get("name") if isinstance(item, Mapping) else getattr(item, "name", "")
    return str(raw or _item_id(item) or "This item").strip()


async def _load_session_object(db: Any, session_id: str, item_id: str) -> WorldEntity | None:
    if db is None or not session_id or not item_id:
        return None
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == session_id,
            WorldEntity.entity_type == "OBJECT",
            func.upper(WorldEntity.id) == item_id.upper(),
        )
    )
    return res.scalars().first()


async def resolve_item_resource_cfg(
    db: Any, session_id: str, item: Any
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Returns ``(normalized_resource_cfg, metadata_dict)``, falling back to the DB row."""
    cfg = item_resource_of(item)
    meta = (
        dict(item.get("metadata_json") or {})
        if isinstance(item, Mapping)
        else dict(getattr(item, "metadata_json", None) or {})
    )
    if cfg is not None:
        return cfg, meta
    if (
        isinstance(item, Mapping)
        and isinstance(item.get("metadata_json"), Mapping)
        and ITEM_RESOURCE_KEY in item["metadata_json"]
    ):
        return None, meta
    ent = await _load_session_object(db, session_id, _item_id(item))
    if ent is None:
        return None, meta
    ent_meta = dict(ent.metadata_json or {})
    return item_resource_of(ent), ent_meta or meta


async def fire_depleted_hooks(
    manager: Any, item_id: str, meta: Mapping[str, Any], item_name: str = ""
) -> list[Any]:
    """Runs ``on_depleted_script`` and ``on_depleted_text`` once (with recursion guard)."""
    running: set[str] = getattr(manager, _DEPLETED_GUARD_ATTR, set())
    key = item_id.upper()
    if key and key in running:
        return []
    script = str(meta.get("on_depleted_script") or "").strip()
    text = str(meta.get("on_depleted_text") or "").strip()
    if not script and not text:
        return []
    next_running = {*running, key} if key else set(running)
    setattr(manager, _DEPLETED_GUARD_ATTR, next_running)
    messages: list[Any] = []
    try:
        if script:
            messages.extend(
                await _run_lifecycle_script(
                    manager,
                    script,
                    f"resource:{item_id or item_name}:on_depleted",
                    {"item": {"id": item_id, "name": item_name}},
                )
            )
        if text:
            await _maybe_save_system(manager, text)
            messages.append(ScriptMessage(text, role="system"))
    finally:
        setattr(manager, _DEPLETED_GUARD_ATTR, running)
    return messages


async def apply_changeset_depletions(manager: Any, depleted_ids: list[str]) -> list[Any]:
    """Fires ``on_depleted`` hooks for items depleted by a running script."""
    if not depleted_ids or not are_item_resources_enabled(getattr(manager, "adventure", None)):
        return []
    state = getattr(manager, "state", None)
    db = getattr(manager, "db", None)
    session_id = str(getattr(state, "session_id", "") or getattr(manager, "game_id", "") or "")
    seen: set[str] = set()
    messages: list[Any] = []
    for raw_id in depleted_ids:
        item_id = str(raw_id or "").strip()
        upper = item_id.upper()
        if not item_id or upper in seen:
            continue
        seen.add(upper)
        ent = await _load_session_object(db, session_id, item_id)
        if ent is None:
            continue
        meta = dict(ent.metadata_json or {})
        messages.extend(await fire_depleted_hooks(manager, ent.id, meta, str(ent.name or ent.id)))
    return messages


def _empty_result() -> dict[str, Any]:
    return {
        "has_resource": False,
        "allowed": True,
        "depleted": False,
        "new_current": None,
        "message": None,
        "extra_messages": [],
        "view": None,
    }


async def _spend_carried_stack(manager: Any, base_id: str, amount: int) -> list[Any]:
    """Takes ``amount`` off the carried stack; returns the messages of its own triggers."""
    state = manager.state
    states = dict(state.entity_states or {})
    for entry in manager.avatar.inventory or []:
        if not has_item_stack(entry) or stack_base_id(entry, states) != base_id.upper():
            continue
        held = stack_quantity(entry, states)
        taken = min(held, amount)
        pile_id = str(entry["id"])
        states[pile_id] = {**(states.get(pile_id) or {}), QUANTITY_KEY: held - taken}
        amount -= taken
    state.entity_states = states
    flag_modified(state, "entity_states")
    return await settle_and_notify(manager)


async def check_and_spend_item_resource(
    manager: Any,
    item: Any,
    *,
    amount: int | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Checks if ``item`` can pay its resource cost and spends it into ``entity_states``.

    A resource that is a stack item is paid from the stack the protagonist carries.
    """
    if not are_item_resources_enabled(getattr(manager, "adventure", None)):
        return _empty_result()
    state = getattr(manager, "state", None)
    db = getattr(manager, "db", None)
    session_id = str(getattr(state, "session_id", "") or getattr(manager, "game_id", "") or "")
    item_id = _item_id(item)
    cfg, meta = await resolve_item_resource_cfg(db, session_id, item)
    if cfg is None or not item_id:
        return _empty_result()

    states = dict(getattr(state, "entity_states", None) or {})
    item_stub = {
        "id": item_id,
        "name": _item_name(item),
        "metadata_json": {**meta, ITEM_RESOURCE_KEY: cfg},
    }
    inventory = getattr(getattr(manager, "avatar", None), "inventory", None)
    view = effective_resource_view(item_stub, states, inventory)
    if view is None:
        return _empty_result()

    cost = int(view["cost_per_use"]) if amount is None else max(0, int(amount))
    if cost > 0 and int(view["current"]) < cost:
        return {
            "has_resource": True,
            "allowed": False,
            "depleted": False,
            "new_current": int(view["current"]),
            "message": empty_resource_message(item_stub, view, _item_name(item)),
            "extra_messages": [],
            "view": view,
        }

    new_current = max(0, int(view["current"]) - cost)
    depleted = int(view["current"]) > 0 and new_current == 0
    extra_messages: list[Any] = []
    linked_id = linked_item_id(cfg)
    if persist and linked_id:
        if cost:
            extra_messages.extend(await _spend_carried_stack(manager, linked_id, cost))
    elif persist and state is not None:
        entry = dict(states.get(item_id) or {})
        entry[RESOURCE_CURRENT_STATE_KEY] = new_current
        states[item_id] = entry
        state.entity_states = states
        flag_modified(state, "entity_states")

    if depleted and persist:
        extra_messages.extend(await fire_depleted_hooks(manager, item_id, meta, _item_name(item)))

    updated_view = {**view, "current": new_current, "is_empty": new_current <= 0}
    return {
        "has_resource": True,
        "allowed": True,
        "depleted": depleted,
        "new_current": new_current,
        "message": None,
        "extra_messages": extra_messages,
        "view": updated_view,
    }
