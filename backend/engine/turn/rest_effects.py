"""What a rest does besides moving the clock: recovery, status effects and ``on_rest`` scripts.

Recovery counts the time that really passed, so an interrupted rest helps in part. Status effects
need a rest that ran to its end. Going back in time never heals; only the status effects of the
item that did it apply then. Spec: docs/specs/resting.md.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from backend.engine.rules.rest_time import rest_unit_ticks
from backend.engine.rules.resting import RECOVERY_KEYS, rest_settings, session_skip_clock
from backend.engine.turn.status_effect_flow import (
    apply_script_status_changeset,
    fire_protagonist_vital_triggers,
)

ON_REST_TRIGGER = "on_rest"
_RECOVERY_NAMES = {"hp": "HP", "stamina": "stamina", "mana": "mana"}


def effects_of(manager: Any, rest: Any) -> dict[str, Any]:
    """The item's own effects, else the adventure's (which a journey back does not get)."""
    own = rest.source.effects if rest.source else None
    if own is not None:
        return own
    if rest.is_rewind:
        return {}
    config = session_skip_clock(manager.state, manager.adventure).time_config
    return rest_settings(config).effects or {}


def recover(manager: Any, rest: Any, effects: dict[str, Any]) -> dict[str, int]:
    """Restores HP, stamina and mana for the time that passed; returns what was gained."""
    if rest.is_rewind or not effects:
        return {}
    clock = session_skip_clock(manager.state, manager.adventure)
    units = rest.passed / rest_unit_ticks(clock.time_system, clock.time_config)
    avatar, gained = manager.avatar, {}
    for key in RECOVERY_KEYS:
        now, top = int(getattr(avatar, key) or 0), int(getattr(avatar, f"max_{key}") or 0)
        gain = min(top - now, round(top * effects[f"{key}_per_hour"] * units / 100))
        if gain > 0:
            setattr(avatar, key, now + gain)
            gained[key] = gain
    return gained


def recovery_text(gained: dict[str, int]) -> str:
    return ", ".join(f"+{amount} {_RECOVERY_NAMES[key]}" for key, amount in gained.items())


def _long_enough(manager: Any, rest: Any, effects: dict[str, Any]) -> bool:
    clock = session_skip_clock(manager.state, manager.adventure)
    least = clock.ticks(effects.get("min_duration") or "0") or 0
    return rest.passed >= abs(least)


async def change_status_effects(manager: Any, rest: Any, effects: dict[str, Any]) -> list[Any]:
    """Cures and sets the configured status effects after a rest that ran to its end."""
    if rest.interrupted or not effects or not _long_enough(manager, rest, effects):
        return []
    ops = [
        *({"op": "remove", "effect_id": effect} for effect in effects["cure_status_effects"]),
        *({"op": "add", "effect_id": effect} for effect in effects["apply_status_effects"]),
    ]
    if not ops:
        return []
    return await apply_script_status_changeset(
        manager, SimpleNamespace(player_status_effect_ops=ops)
    )


async def run_recovery_triggers(manager: Any, old_hp: int) -> list[Any]:
    """The protagonist's own ``on_hp_change`` script when the rest healed them."""
    status = list(manager.avatar.status_effects or [])
    return await fire_protagonist_vital_triggers(manager, old_hp, status)


def _script_view(rest: Any) -> dict[str, Any]:
    """The ``rest`` variable of an ``on_rest`` script."""
    source = rest.source
    return {
        "minutes": -rest.passed if rest.is_rewind else rest.passed,
        "is_rewind": rest.is_rewind,
        "interrupted": rest.interrupted,
        "item_id": source.item_id if source else None,
        "label": source.label if source else None,
    }


async def run_on_rest_scripts(manager: Any, rest: Any) -> list[Any]:
    """Adventure and chapter scripts with the trigger ``on_rest`` (target: the item used)."""
    runner = manager._get_script_runner()
    if not any(s.get("trigger") == ON_REST_TRIGGER for s in runner.scripts if isinstance(s, dict)):
        return []
    context = await manager._build_script_context()
    target = rest.source.item_id if rest.source else None
    changeset = runner.run_trigger(
        ON_REST_TRIGGER, context, target, extra_scope={"rest": _script_view(rest)}
    )
    if not changeset.has_changes:
        return []
    return list(await manager._apply_script_changeset(changeset))
