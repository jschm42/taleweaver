"""Turn-side execution for status-effect ticks, lifecycle scripts, and vital triggers."""

from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.rules.game_clock import get_elapsed_ticks, read_clock
from backend.engine.rules.rule_engine import ProtagonistDownError
from backend.engine.rules.status_effect_runtime import (
    apply_resource_deltas,
    apply_status_effect,
    clear_status_effects,
    get_status_catalog,
    remove_status_effect,
)
from backend.engine.rules.status_effect_stepper import (
    DEFAULT_MAX_CATCHUP_TICKS,
    step_due_time_status_effects,
    step_turn_status_effects,
)
from backend.engine.scripting.context import ScriptMessage

logger = logging.getLogger(__name__)


def _mark_modified(obj: Any, field: str) -> None:
    if obj is not None and hasattr(obj, "_sa_instance_state"):
        flag_modified(obj, field)


def _time_config_of(manager: Any) -> dict[str, Any]:
    state = getattr(manager, "state", None)
    adv = getattr(manager, "adventure", None)
    cfg = getattr(state, "time_config", None) or getattr(adv, "time_config", None) or {}
    return cfg if isinstance(cfg, dict) else {}


async def _maybe_save_system(manager: Any, text: str) -> None:
    saver = getattr(manager, "_save_chat_message", None)
    if callable(saver):
        await saver("system", text)


async def _run_lifecycle_script(
    manager: Any,
    script_code: str,
    script_name: str,
    extra_vars: dict[str, Any],
) -> list[Any]:
    if not script_code or not str(script_code).strip():
        return []
    get_runner = getattr(manager, "_get_script_runner", None)
    build_ctx = getattr(manager, "_build_script_context", None)
    apply_cs = getattr(manager, "_apply_script_changeset", None)
    if not (callable(get_runner) and callable(build_ctx) and callable(apply_cs)):
        return []
    runner = get_runner()
    if runner is None:
        return []
    context = await build_ctx()
    script_spec = {
        "id": script_name,
        "name": script_name,
        "trigger": script_name,
        "code": script_code,
    }
    try:
        runner.run_script(script_spec, context, extra_vars)
    except Exception as exc:
        logger.warning("Status effect lifecycle script '%s' failed: %s", script_name, exc)
        return []
    if not getattr(context.changeset, "has_changes", False):
        return []
    return list(await apply_cs(context.changeset))


async def _run_single_protagonist_hook(
    manager: Any,
    prot_meta: dict[str, Any],
    script_key: str,
    text_key: str,
    trigger_name: str,
    guard_attr: str,
) -> list[Any]:
    if getattr(manager, guard_attr, False):
        return []
    messages: list[Any] = []
    setattr(manager, guard_attr, True)
    try:
        code = prot_meta.get(script_key)
        inline_runner = getattr(manager, "_execute_inline_script", None)
        if code and callable(inline_runner):
            messages.extend(await inline_runner(code, trigger_name, "protagonist"))
        text = prot_meta.get(text_key)
        if text:
            await _maybe_save_system(manager, str(text))
            messages.append(ScriptMessage(str(text), role="system"))
    finally:
        setattr(manager, guard_attr, False)
    return messages


async def fire_protagonist_vital_triggers(
    manager: Any,
    old_hp: int,
    old_status: list[Any],
) -> list[Any]:
    """Runs protagonist ``on_hp_change`` / ``on_status_change`` scripts when values changed."""
    avatar = getattr(manager, "avatar", None)
    if avatar is None:
        return []
    prot_meta = getattr(avatar, "stats", None) or {}
    if not isinstance(prot_meta, dict):
        return []
    messages: list[Any] = []
    if int(getattr(avatar, "hp", 0) or 0) != old_hp:
        messages.extend(
            await _run_single_protagonist_hook(
                manager,
                prot_meta,
                "on_hp_change_script",
                "on_hp_change_text",
                "on_hp_change",
                "_in_protagonist_hp_trigger",
            )
        )
    if list(getattr(avatar, "status_effects", None) or []) != old_status:
        messages.extend(
            await _run_single_protagonist_hook(
                manager,
                prot_meta,
                "on_status_change_script",
                "on_status_change_text",
                "on_status_change",
                "_in_protagonist_status_trigger",
            )
        )
    return messages


async def apply_status_apply_hooks(
    manager: Any,
    target: Any,
    applied_infos: list[dict[str, Any]],
    *,
    npc_id: Optional[str] = None,
) -> list[Any]:
    """Applies ``on_apply_effects`` and runs ``on_apply_script`` for newly applied effects."""
    messages: list[Any] = []
    state = getattr(manager, "state", None)
    elapsed = get_elapsed_ticks(state) if state is not None else 0
    catalog = get_status_catalog(
        getattr(manager, "adventure", None), getattr(state, "entity_states", None)
    )
    old_hp = int(getattr(target, "hp", 0) or 0)
    is_avatar = target is getattr(manager, "avatar", None)
    for info in applied_infos:
        if not info.get("applied"):
            continue
        defn = info.get("definition")
        if not isinstance(defn, dict):
            continue
        stacks_added = int(info.get("stacks_added", 0) or 0)
        if not info.get("effects_applied") and stacks_added > 0 and defn.get("on_apply_effects"):
            apply_resource_deltas(target, defn["on_apply_effects"], stacks=stacks_added)
        script_code = str(defn.get("on_apply_script") or "").strip()
        if script_code and (info.get("is_new") or stacks_added > 0):
            from backend.engine.rules.status_effect_runtime import status_effect_script_scope

            extra: dict[str, Any] = {
                "effect": status_effect_script_scope(info["entry"], catalog, elapsed)
            }
            if npc_id:
                extra["npc_id"] = npc_id
            messages.extend(
                await _run_lifecycle_script(
                    manager, script_code, f"status:{info['effect_id']}:on_apply", extra
                )
            )
    if is_avatar and old_hp > 0 and int(getattr(target, "hp", 0) or 0) <= 0:
        target.hp = 0
        raise ProtagonistDownError(f"{getattr(target, 'name', 'Hero')} has fallen! Game Over.")
    return messages


def _replay_ops_list(
    effs: list[Any],
    ops: list[dict[str, Any]],
    catalog: dict[str, dict[str, Any]],
    elapsed: int,
) -> tuple[list[Any], list[dict[str, Any]], list[tuple[str, dict[str, Any]]]]:
    applied_infos: list[dict[str, Any]] = []
    cured_scripts: list[tuple[str, dict[str, Any]]] = []
    for op in ops:
        kind = op.get("op")
        if kind == "add":
            effs, info = apply_status_effect(
                effs,
                op.get("effect_id"),
                catalog=catalog,
                elapsed_ticks=elapsed,
                duration_ticks=op.get("duration_ticks"),
                tick_interval_ticks=op.get("tick_interval_ticks"),
                stacks=int(op.get("stacks") or 1),
                source_id=str(op.get("source_id") or "script"),
            )
            applied_infos.append(info)
        elif kind == "remove":
            effs, rem_entry, rem_defn = remove_status_effect(
                effs, op.get("effect_id"), catalog=catalog, elapsed_ticks=elapsed
            )
            if rem_entry and rem_defn and rem_defn.get("on_cure_script"):
                cured_scripts.append((str(rem_defn["on_cure_script"]), rem_entry))
        elif kind == "clear":
            effs, cleared = clear_status_effects(
                effs,
                catalog=catalog,
                category=op.get("category"),
                tag=op.get("tag"),
                elapsed_ticks=elapsed,
            )
            for rem_entry, rem_defn in cleared:
                if rem_defn and rem_defn.get("on_cure_script"):
                    cured_scripts.append((str(rem_defn["on_cure_script"]), rem_entry))
    return effs, applied_infos, cured_scripts


async def apply_script_status_changeset(manager: Any, changeset: Any) -> list[Any]:
    """Replays player status ops and queued NPC status hooks from a ``ScriptChangeset``."""
    messages: list[Any] = []
    avatar = getattr(manager, "avatar", None)
    state = getattr(manager, "state", None)
    entity_states = getattr(state, "entity_states", None) if state is not None else None
    catalog = get_status_catalog(getattr(manager, "adventure", None), entity_states)
    elapsed = get_elapsed_ticks(state) if state is not None else 0

    ops = list(getattr(changeset, "player_status_effect_ops", None) or [])
    legacy_add = list(getattr(changeset, "player_status_effects_add", None) or [])
    legacy_rem = list(getattr(changeset, "player_status_effects_remove", None) or [])
    if not ops and (legacy_add or legacy_rem):
        ops = [{"op": "add", "effect_id": a} for a in legacy_add] + [
            {"op": "remove", "effect_id": r} for r in legacy_rem
        ]

    if avatar is not None and ops:
        old_status = list(getattr(avatar, "status_effects", None) or [])
        effs, applied_infos, cured_scripts = _replay_ops_list(
            list(old_status), ops, catalog, elapsed
        )
        avatar.status_effects = effs
        _mark_modified(avatar, "status_effects")
        if applied_infos:
            messages.extend(await apply_status_apply_hooks(manager, avatar, applied_infos))
        if cured_scripts:
            messages.extend(await apply_status_cure_hooks(manager, cured_scripts))
        if list(avatar.status_effects or []) != old_status:
            messages.extend(
                await fire_protagonist_vital_triggers(
                    manager, int(getattr(avatar, "hp", 0) or 0), old_status
                )
            )

    for hook in getattr(changeset, "pending_status_hooks", None) or []:
        code = str(hook.get("code") or "").strip()
        if code:
            messages.extend(
                await _run_lifecycle_script(
                    manager, code, str(hook.get("name") or "status_hook"), hook.get("extra") or {}
                )
            )
    return messages


async def apply_status_cure_hooks(
    manager: Any,
    cured_entries: list[tuple[str, dict[str, Any]]],
    *,
    npc_id: Optional[str] = None,
) -> list[Any]:
    """Runs ``on_cure_script`` with ``effect`` in scope for removed status effects."""
    if not cured_entries:
        return []
    state = getattr(manager, "state", None)
    elapsed = get_elapsed_ticks(state) if state is not None else 0
    catalog = get_status_catalog(
        getattr(manager, "adventure", None), getattr(state, "entity_states", None)
    )
    from backend.engine.rules.status_effect_runtime import status_effect_script_scope

    messages: list[Any] = []
    for cure_code, cure_entry in cured_entries:
        scope = status_effect_script_scope(cure_entry, catalog, elapsed)
        extra: dict[str, Any] = {"effect": scope}
        if npc_id:
            extra["npc_id"] = npc_id
        messages.extend(
            await _run_lifecycle_script(
                manager, cure_code, f"status:{scope['effect_id']}:on_cure", extra
            )
        )
    return messages


async def _emit_step_side_effects(
    manager: Any,
    step_result: dict[str, Any],
    *,
    npc_id: Optional[str] = None,
    save_messages: bool = True,
) -> list[Any]:
    messages: list[Any] = []
    for text in step_result.get("messages") or []:
        if save_messages:
            await _maybe_save_system(manager, text)
        messages.append(ScriptMessage(text, role="system"))

    for evt in step_result.get("tick_events") or []:
        script_code = evt.get("script")
        if script_code:
            extra = {"effect": evt["effect"]}
            if npc_id:
                extra["npc_id"] = npc_id
            messages.extend(
                await _run_lifecycle_script(
                    manager, script_code, f"status:{evt['effect_id']}:on_tick", extra
                )
            )

    for evt in step_result.get("expired_events") or []:
        script_code = evt.get("script")
        if script_code:
            extra = {"effect": evt["effect"]}
            if npc_id:
                extra["npc_id"] = npc_id
            messages.extend(
                await _run_lifecycle_script(
                    manager, script_code, f"status:{evt['effect_id']}:on_expire", extra
                )
            )
    return messages


def _npc_entries_with_status(entity_states: Any) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(entity_states, dict):
        return []
    return [
        (key, val)
        for key, val in entity_states.items()
        if not key.startswith("__")
        and isinstance(val, dict)
        and isinstance(val.get("status_effects"), list)
        and len(val["status_effects"]) > 0
    ]


async def process_due_clock_status_effects(
    manager: Any,
    *,
    up_to_tick: Optional[int] = None,
    is_travel_jump: bool = False,
) -> list[Any]:
    """Chronologically fires due ``time_ticks`` status effects up to ``up_to_tick``."""
    state = getattr(manager, "state", None)
    avatar = getattr(manager, "avatar", None)
    if state is None or avatar is None:
        return []
    entity_states = getattr(state, "entity_states", None)
    catalog = get_status_catalog(getattr(manager, "adventure", None), entity_states)
    elapsed = get_elapsed_ticks(state) if up_to_tick is None else int(up_to_tick)
    time_cfg = _time_config_of(manager)
    max_catchup = int(time_cfg.get("max_catchup_ticks") or DEFAULT_MAX_CATCHUP_TICKS)
    clamp_hp = bool(is_travel_jump or time_cfg.get("clamp_to_1_hp_on_travel"))

    old_hp = int(getattr(avatar, "hp", 0) or 0)
    old_status = list(getattr(avatar, "status_effects", None) or [])

    avatar_res = step_due_time_status_effects(
        avatar,
        elapsed,
        catalog,
        max_catchup_ticks=max_catchup,
        clamp_hp_to_1=clamp_hp,
    )
    if avatar_res["changed"]:
        _mark_modified(avatar, "status_effects")

    messages = await _emit_step_side_effects(manager, avatar_res)

    npc_changed = False
    for npc_id, npc_state in _npc_entries_with_status(entity_states):
        npc_res = step_due_time_status_effects(
            npc_state, elapsed, catalog, max_catchup_ticks=max_catchup
        )
        if npc_res["changed"]:
            npc_changed = True
        messages.extend(
            await _emit_step_side_effects(manager, npc_res, npc_id=npc_id, save_messages=False)
        )
    if npc_changed:
        _mark_modified(state, "entity_states")

    messages.extend(await fire_protagonist_vital_triggers(manager, old_hp, old_status))
    if old_hp > 0 and int(getattr(avatar, "hp", 0) or 0) <= 0:
        avatar.hp = 0
        raise ProtagonistDownError(f"{getattr(avatar, 'name', 'Hero')} has fallen! Game Over.")
    return messages


async def process_turn_boundary_status_effects(manager: Any) -> list[Any]:
    """Executes ``tick_mode == 'turns'`` and legacy bare-string ticks on turn close."""
    state = getattr(manager, "state", None)
    avatar = getattr(manager, "avatar", None)
    if avatar is None:
        return []
    entity_states = getattr(state, "entity_states", None) if state is not None else None
    is_paused = bool(read_clock(entity_states).get("paused"))
    catalog = get_status_catalog(getattr(manager, "adventure", None), entity_states)
    elapsed = get_elapsed_ticks(state) if state is not None else 0

    old_hp = int(getattr(avatar, "hp", 0) or 0)
    old_status = list(getattr(avatar, "status_effects", None) or [])

    avatar_res = step_turn_status_effects(
        avatar, catalog, is_paused=is_paused, elapsed_ticks=elapsed
    )
    if avatar_res["changed"]:
        _mark_modified(avatar, "status_effects")

    messages = await _emit_step_side_effects(manager, avatar_res, save_messages=False)

    npc_changed = False
    for npc_id, npc_state in _npc_entries_with_status(entity_states):
        npc_res = step_turn_status_effects(
            npc_state, catalog, is_paused=is_paused, elapsed_ticks=elapsed
        )
        if npc_res["changed"]:
            npc_changed = True
        messages.extend(
            await _emit_step_side_effects(manager, npc_res, npc_id=npc_id, save_messages=False)
        )
    if npc_changed and state is not None:
        _mark_modified(state, "entity_states")

    messages.extend(await fire_protagonist_vital_triggers(manager, old_hp, old_status))
    if old_hp > 0 and int(getattr(avatar, "hp", 0) or 0) <= 0:
        avatar.hp = 0
        raise ProtagonistDownError(f"{getattr(avatar, 'name', 'Hero')} has fallen! Game Over.")
    return messages
