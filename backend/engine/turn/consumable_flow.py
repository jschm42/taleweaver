"""Turn-side protagonist consumable pipeline: vitals, cures, statuses, hooks, and item removal."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.interaction.action_guard_flow import check_item_action_guard
from backend.engine.rules.consumable_pipeline import (
    format_consume_summary,
    resolve_consumable_effects,
)
from backend.engine.rules.game_clock import get_elapsed_ticks
from backend.engine.rules.rule_engine import ProtagonistDownError
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.scripting.context import ScriptMessage
from backend.engine.turn.status_effect_flow import (
    _mark_modified,
    _maybe_save_system,
    _run_lifecycle_script,
    apply_status_apply_hooks,
    apply_status_cure_hooks,
    fire_protagonist_vital_triggers,
)


def _find_inventory_consumable(
    avatar: Any, item_name: str
) -> tuple[Optional[dict[str, Any]], Optional[int]]:
    needle = str(item_name or "").strip().lower()
    if not needle:
        return None, None
    for idx, inv_item in enumerate(list(getattr(avatar, "inventory", None) or [])):
        if not isinstance(inv_item, dict):
            continue
        if str(inv_item.get("item_type") or "").upper() != "CONSUMABLE":
            continue
        name = str(inv_item.get("name") or "").strip().lower()
        eid = str(inv_item.get("id") or "").strip().lower()
        if needle in (name, eid):
            return inv_item, idx
    return None, None


async def execute_protagonist_consume(
    manager: Any,
    item_name: str,
    *,
    rng: Optional[Any] = None,
) -> dict[str, Any]:
    """Applies a consumable in ``manager.avatar.inventory`` and runs all declarative hooks."""
    avatar = getattr(manager, "avatar", None)
    state = getattr(manager, "state", None)
    item, item_idx = _find_inventory_consumable(avatar, item_name)
    if avatar is None or item is None or item_idx is None:
        return {
            "found": False,
            "message": f"You do not have the consumable '{item_name}'.",
            "extra_messages": [],
            "deltas": {},
        }

    allowed, guard_reason = await check_item_action_guard(manager, item, "use")
    if not allowed:
        return {
            "found": True,
            "blocked": True,
            "message": guard_reason or f"{item.get('name') or item_name} cannot be used right now.",
            "extra_messages": [],
            "deltas": {},
        }

    entity_states = getattr(state, "entity_states", None) if state is not None else None
    catalog = get_status_catalog(getattr(manager, "adventure", None), entity_states)
    elapsed = get_elapsed_ticks(state) if state is not None else 0
    old_hp = int(getattr(avatar, "hp", 0) or 0)
    old_status = list(getattr(avatar, "status_effects", None) or [])

    result = resolve_consumable_effects(
        avatar, item, catalog=catalog, elapsed_ticks=elapsed, rng=rng
    )

    new_inv = [row for i, row in enumerate(list(avatar.inventory or [])) if i != item_idx]
    avatar.inventory = new_inv
    _mark_modified(avatar, "inventory")
    if result["status_changed"]:
        _mark_modified(avatar, "status_effects")

    if hasattr(manager, "combat"):
        manager.combat._last_consumable_deltas = result["deltas"]

    extra_messages: list[Any] = []
    extra_messages.extend(await apply_status_cure_hooks(manager, result["cured_scripts"]))
    extra_messages.extend(await apply_status_apply_hooks(manager, avatar, result["applied_infos"]))

    on_consume_script = result.get("on_consume_script")
    if on_consume_script:
        extra_messages.extend(
            await _run_lifecycle_script(
                manager,
                on_consume_script,
                f"consumable:{item.get('id') or item_name}:on_consume",
                {"item": item},
            )
        )
    if result.get("on_consume_text"):
        text = str(result["on_consume_text"])
        await _maybe_save_system(manager, text)
        extra_messages.append(ScriptMessage(text, role="system"))

    extra_messages.extend(await fire_protagonist_vital_triggers(manager, old_hp, old_status))
    if old_hp > 0 and int(getattr(avatar, "hp", 0) or 0) <= 0:
        avatar.hp = 0
        raise ProtagonistDownError(f"{getattr(avatar, 'name', 'Hero')} has fallen! Game Over.")

    summary = format_consume_summary(
        str(getattr(avatar, "name", "Hero")),
        str(item.get("name") or item_name),
        result,
    )
    return {
        "found": True,
        "message": summary,
        "extra_messages": extra_messages,
        "deltas": result["deltas"],
        "result": result,
    }
