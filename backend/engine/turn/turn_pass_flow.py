"""Turn-pass building blocks shared by the strict and chat-mode LLM cycles.

- Guardrail chain (Pass 1.5): validates/reverts Pass 1 state changes, then applies the event.
- In-game turns: status-effect ticks and the `on_turn_end` / `on_turn_start` scripts only
  run when the player's scene or the active sequence changed. The clock itself advances
  once per narrated player message (`game_clock_flow.tick_after_narration`).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from backend.engine.rules.rule_engine import GameEvent, GameOverException
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.open_turn import mark_applying
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.status_effect_flow import process_turn_boundary_status_effects

logger = logging.getLogger(__name__)

# (manager method, whether it receives the player's message)
_GUARDRAIL_STEPS: tuple[tuple[str, bool], ...] = (
    ("_enforce_constructable_combination", True),
    ("_enforce_no_dynamic_item_generation", False),
    ("_enforce_container_unlock_guardrails", True),
    ("_enforce_exit_unlock_guardrails", True),
    ("_enforce_switch_transition_guardrails", True),
    ("_enforce_npc_movement_guardrails", False),
    ("_enforce_hidden_entity_reveal", True),
)


def sse_system(content: str) -> str:
    return f"event: system\ndata: {json.dumps({'role': 'system', 'content': content})}\n\n"


def sse_role_message(message: Any) -> str:
    role = getattr(message, "role", "system")
    payload: dict[str, Any] = {"role": role, "content": str(message)}
    if getattr(message, "raw", False):
        payload["raw"] = True
    return f"event: {role}\ndata: {json.dumps(payload)}\n\n"


async def run_guardrail_chain(
    manager: Any,
    game_event: GameEvent,
    user_msg: str,
    rule_violations: list[str],
    script_ctx: Any = None,
) -> AsyncGenerator[str]:
    """Runs Pass 1.5 (deterministic rule enforcement) and applies the validated event.

    Violations are appended to `rule_violations` so Pass 2 narrates the failure.
    Soft rules run first, against the sequence active when the message started; their
    outcomes are regular events, not violations.
    """
    active_sequence = AdventureLogic.resolve_active_sequence(manager.adventure, manager.state)
    if getattr(game_event, "triggered_soft_rule_ids", None):
        mark_applying(manager.state)
    for message in await manager.guardrails._enforce_soft_rules(game_event, active_sequence):
        yield sse_system(message)
    await manager.guardrails._block_script_only_reveals(game_event)
    # Handovers first: a handed item is moved by the engine, never removed by the GM.
    await manager.guardrails._enforce_item_handovers(game_event, user_msg)
    # Before crafting, which adds its own (legitimate) ingredient removals.
    kept_quest_items = await manager.guardrails._enforce_inventory_removals(game_event, user_msg)
    rule_violations.extend(kept_quest_items)
    # Pass 1 sometimes books a handover as a plain removal: let the small model sort it out.
    await manager.guardrails._recover_handovers_from_removals(game_event, user_msg)

    for method_name, takes_user_msg in _GUARDRAIL_STEPS:
        enforce = getattr(manager, method_name)
        args = (game_event, user_msg) if takes_user_msg else (game_event,)
        messages = await enforce(*args)
        rule_violations.extend(messages)
        for message in messages:
            await manager._save_chat_message("system", message)
            yield sse_system(message)
        if method_name == "_enforce_no_dynamic_item_generation":
            guard_msgs = await manager.guardrails._enforce_item_action_guards(game_event)
            rule_violations.extend(guard_msgs)
            for msg in guard_msgs:
                await manager._save_chat_message("system", msg)
                yield sse_system(msg)

    # Last, once it is settled which item changes stay (crafting adds its ingredients).
    for message in await manager.guardrails._enforce_stack_amounts(game_event):
        rule_violations.append(message)
        await manager._save_chat_message("system", message)
        yield sse_system(message)

    await manager.store_held_messages()
    await manager._enforce_quest_and_award_guardrails(game_event)
    rule_violations.extend(
        await manager._enforce_win_and_loss_guardrails(game_event, script_context=script_ctx)
    )
    # From here on the outcome gets saved: a retry of this turn must not judge it again.
    mark_applying(manager.state)
    for system_message in await manager._apply_game_event(game_event):
        if isinstance(system_message, str) and system_message.startswith("Movement blocked:"):
            rule_violations.append(system_message)
        yield sse_role_message(system_message)


def turn_anchor(state: Any) -> tuple[Any, Any]:
    """Snapshot of what defines an in-game turn: the scene and the active sequence."""
    return (state.current_scene_id, state.active_sequence_id)


def crossed_turn_boundary(state: Any, anchor: tuple[Any, Any] | None) -> bool:
    if anchor is None:
        return False
    return turn_anchor(state) != anchor


async def _run_turn_script(manager: Any, script_runner: Any, trigger: str) -> AsyncGenerator[str]:
    script_ctx = await manager._build_script_context()
    changeset = script_runner.run_trigger(trigger, script_ctx)
    if not changeset.has_changes:
        return
    for system_message in await manager._apply_script_changeset(changeset):
        yield sse_role_message(system_message)


async def advance_in_game_turn(
    manager: Any, script_runner: Any, game_event: Any = None
) -> AsyncGenerator[str]:
    """Closes the current in-game turn and opens the next one.

    Order: `on_turn_end` (old turn) -> status ticks -> `on_turn_start` (new turn).
    The in-game time is advanced by the narration tick, not here.
    """
    try:
        if script_runner.scripts:
            async for event in _run_turn_script(manager, script_runner, "on_turn_end"):
                yield event

        for tick_message in await process_turn_boundary_status_effects(manager):
            yield sse_role_message(tick_message)

        if script_runner.scripts:
            async for event in _run_turn_script(manager, script_runner, "on_turn_start"):
                yield event
    except GameOverException as goe:
        await end_or_respawn(manager, goe, game_event)
