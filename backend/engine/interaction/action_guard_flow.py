"""Shared async helpers that enforce item action guards across all gameplay paths."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from backend.engine.features.rules import are_action_guards_enabled
from backend.engine.interaction.command_parser import CommandParser
from backend.engine.rules.action_guards import (
    ACTION_GUARDS_KEY,
    action_guards_of,
    evaluate_action_guard,
    normalize_action_name,
)
from backend.models.world_entity import WorldEntity


def _item_id(item: Any) -> str:
    raw = item.get("id") if isinstance(item, dict) else getattr(item, "id", "")
    return str(raw or "").strip()


def _item_name(item: Any) -> str:
    raw = item.get("name") if isinstance(item, dict) else getattr(item, "name", "")
    return str(raw or _item_id(item) or "This item").strip()


async def resolve_item_guards(db: Any, session_id: str, item: Any) -> dict[str, dict[str, str]]:
    """Returns guards on ``item``, falling back to the session's ``WorldEntity`` row."""
    guards = action_guards_of(item)
    if guards:
        return guards
    if not isinstance(item, dict) or db is None or not session_id:
        return {}
    meta = item.get("metadata_json")
    if isinstance(meta, dict) and ACTION_GUARDS_KEY in meta:
        return {}
    item_id = _item_id(item)
    if not item_id:
        return {}
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == session_id,
            WorldEntity.entity_type == "OBJECT",
            func.upper(WorldEntity.id) == item_id.upper(),
        )
    )
    ent = res.scalars().first()
    return action_guards_of(ent) if ent is not None else {}


async def check_item_action_guard(
    manager: Any,
    item: Any,
    action: str,
    *,
    context: Any = None,
) -> tuple[bool, str | None]:
    """Evaluates ``action`` guard on ``item``; builds ``GameContext`` only when needed."""
    if not are_action_guards_enabled(getattr(manager, "adventure", None)):
        return True, None
    normalized = normalize_action_name(action)
    if not normalized:
        return True, None
    state = getattr(manager, "state", None)
    session_id = str(getattr(state, "session_id", "") or getattr(manager, "game_id", "") or "")
    guards = await resolve_item_guards(getattr(manager, "db", None), session_id, item)
    if normalized not in guards:
        return True, None
    ctx = context if context is not None else await manager._build_script_context()
    return evaluate_action_guard(
        {"metadata_json": {ACTION_GUARDS_KEY: guards}},
        normalized,
        ctx,
        item_name=_item_name(item),
    )


async def split_guarded_items(
    manager: Any,
    items: list[Any],
    action: str,
    *,
    context: Any = None,
) -> tuple[list[Any], list[str]]:
    """Splits ``items`` into ``(allowed, refusal_messages)``, sharing one ``GameContext``."""
    if not items or not are_action_guards_enabled(getattr(manager, "adventure", None)):
        return list(items), []
    normalized = normalize_action_name(action)
    if not normalized:
        return list(items), []
    state = getattr(manager, "state", None)
    session_id = str(getattr(state, "session_id", "") or getattr(manager, "game_id", "") or "")
    db = getattr(manager, "db", None)
    allowed: list[Any] = []
    refusals: list[str] = []
    ctx = context
    for item in items:
        guards = await resolve_item_guards(db, session_id, item)
        if normalized not in guards:
            allowed.append(item)
            continue
        if ctx is None:
            ctx = await manager._build_script_context()
        ok, reason = evaluate_action_guard(
            {"metadata_json": {ACTION_GUARDS_KEY: guards}},
            normalized,
            ctx,
            item_name=_item_name(item),
        )
        if ok:
            allowed.append(item)
        else:
            refusals.append(reason or f"{_item_name(item)} cannot be moved right now.")
    return allowed, refusals


async def check_equip_slash_guards(manager: Any, user_msg: str) -> str | None:
    """Checks ``unequip`` (including on replaced items) and ``equip`` guards for slash commands."""
    parts = (user_msg or "").strip().split(" ", 1)
    cmd = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""
    if cmd == "/equip":
        item_to_equip, currently_equipped, _slot = CommandParser.resolve_equip_targets(
            manager.avatar, args
        )
        if currently_equipped is not None:
            ok, reason = await check_item_action_guard(manager, currently_equipped, "unequip")
            if not ok:
                return reason
        if item_to_equip is not None:
            ok, reason = await check_item_action_guard(manager, item_to_equip, "equip")
            if not ok:
                return reason
        return None
    if cmd == "/unequip":
        currently_equipped, _slot = CommandParser.resolve_unequip_target(manager.avatar, args)
        if currently_equipped is None:
            return None
        ok, reason = await check_item_action_guard(manager, currently_equipped, "unequip")
        return None if ok else reason
    return None
