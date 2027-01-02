"""Inventory drop helpers for ``/drop`` and ``/drop_items`` (#308)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, func, or_, select

from backend.engine.interaction.action_guard_flow import check_item_action_guard
from backend.engine.interaction.container_put import split_item_refs
from backend.engine.interaction.item_stack_flow import entry_label, resolve_amounts
from backend.models.world_entity import WorldEntity

MAX_DROP_PER_ACTION = 20


def find_inventory_item_index(inventory: list[Any], ref: str) -> int:
    """Matches an inventory entry by ``id`` first (case-insensitive), then by ``name``."""
    needle = str(ref or "").strip().lower()
    if not needle:
        return -1
    for idx, item in enumerate(inventory):
        if isinstance(item, dict) and str(item.get("id") or "").strip().lower() == needle:
            return idx
    for idx, item in enumerate(inventory):
        if isinstance(item, dict) and str(item.get("name") or "").strip().lower() == needle:
            return idx
    return -1


async def _load_drop_metadata(handler: Any, dropped_item: dict[str, Any]) -> dict[str, Any]:
    drop_meta = dict(dropped_item.get("metadata_json") or {})
    dropped_id = dropped_item.get("id")
    if not dropped_id or (drop_meta.get("on_drop_script") and drop_meta.get("on_drop_text")):
        return drop_meta
    adv = getattr(handler.manager, "adventure", None)
    adv_id = (
        getattr(adv, "id", None)
        or getattr(handler.avatar, "template_id", None)
        or getattr(handler.state, "template_id", None)
    )
    if not adv_id:
        return drop_meta
    ent_res = await handler.db.execute(
        select(WorldEntity)
        .where(
            func.upper(WorldEntity.id) == str(dropped_id).strip().upper(),
            or_(
                WorldEntity.session_id == handler.game_id,
                and_(
                    WorldEntity.template_id == adv_id,
                    WorldEntity.session_id.is_(None),
                ),
            ),
        )
        .order_by(WorldEntity.session_id.desc().nulls_last())
    )
    db_ent = ent_res.scalars().first()
    if db_ent and db_ent.metadata_json:
        for k, v in db_ent.metadata_json.items():
            drop_meta.setdefault(k, v)
    return drop_meta


async def _drop_one(handler: Any, ref: str) -> tuple[str | None, str | None, list[tuple[str, str]]]:
    """Drops one matching item; returns ``(dropped_name, error_message, extra_events)``."""
    inventory = list(handler.avatar.inventory or [])
    item_idx = find_inventory_item_index(inventory, ref)
    if item_idx == -1:
        return None, f"You don't have '{ref}' in your inventory.", []

    candidate = inventory[item_idx]
    drop_ok, drop_reason = await check_item_action_guard(handler.manager, candidate, "drop")
    if not drop_ok:
        return None, drop_reason or f"{candidate.get('name') or ref} cannot be dropped.", []

    dropped_item = inventory.pop(item_idx)
    dropped_name = entry_label(dropped_item, handler.state.entity_states) or ref
    handler.avatar.inventory = inventory
    await handler._spawn_scene_item(dropped_item)

    events: list[tuple[str, str]] = []
    drop_meta = await _load_drop_metadata(handler, dropped_item)
    dropped_id = dropped_item.get("id")
    if drop_meta.get("on_drop_script") and dropped_id:
        script_msgs = await handler.manager._execute_inline_script(
            drop_meta["on_drop_script"], "on_drop", str(dropped_id)
        )
        for sm in script_msgs:
            events.append((getattr(sm, "role", "system"), str(sm)))
    if drop_meta.get("on_drop_text"):
        text = str(drop_meta["on_drop_text"])
        await handler._save_chat_message("system", text)
        events.append(("system", text))
    return dropped_name, None, events


async def drop_inventory_items(
    handler: Any, raw_args: str, *, multi: bool = False
) -> tuple[str, list[tuple[str, str]]]:
    """Drops one item (``/drop``) or a comma-separated batch (``/drop_items``)."""
    refs = split_item_refs(raw_args)[:MAX_DROP_PER_ACTION] if multi else [raw_args.strip()]
    refs = [ref for ref in refs if ref]
    if not refs:
        usage = "Usage: /drop_items <item>[, <item> ...]" if multi else "Usage: /drop <item name>"
        return usage, []

    errors: list[str] = []
    dropped_names: list[str] = []
    events: list[tuple[str, str]] = []
    for wanted in refs:
        # One by one: an on_drop script of the last item pours split piles together again.
        resolved, too_many = await resolve_amounts(handler.manager, [wanted])
        errors.extend(too_many)
        if not resolved:
            continue
        name, err, item_events = await _drop_one(handler, resolved[0])
        if name:
            dropped_names.append(name)
        elif err:
            errors.append(err)
        events.extend(item_events)

    if not dropped_names:
        return (errors[0] if errors else "Nothing was dropped."), events

    if len(dropped_names) == 1:
        summary = f"You dropped {dropped_names[0]}."
    elif len(set(dropped_names)) == 1:
        summary = f"You dropped {len(dropped_names)}x {dropped_names[0]}."
    else:
        summary = f"You dropped {', '.join(dropped_names)}."
    if errors:
        summary = f"{summary} ({errors[0]})"
    return summary, events
