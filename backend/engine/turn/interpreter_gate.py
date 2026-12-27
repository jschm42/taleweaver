"""When a turn needs Pass 1 (the interpreter) although the engine already knows what happened.

Arrivals and the opening prologue only describe a scene: the engine moved the player, so there is
nothing to interpret. Pass 1 still runs on an arrival while the story's progress depends on the
Game Master's judgement (docs/specs/input_modes.md). Without it the turn applies an empty event
through the same guardrail chain, so guards, reveals and hard rules work as before.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator
from backend.engine.rules.rule_engine import GameEvent, GameOverError
from backend.engine.rules.soft_rules import has_open_soft_rules
from backend.engine.sessions.active_sequence import active_sequence, is_sequence_completed
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.turn_pass_flow import run_guardrail_chain

SOFT_RULES = "soft_rules"
CHAPTER_GOAL = "chapter_goal"
WIN_CONDITION = "win_condition"


def _text(owner: Any, name: str) -> str:
    value = getattr(owner, name, None)
    return value.strip() if isinstance(value, str) else ""


def _judged_win_condition(adventure: Any, state: Any) -> bool:
    """A win condition in prose without a deterministic guard."""

    def value(name: str) -> str:
        return _text(state, name) or _text(adventure, name)

    return bool(value("completed_condition")) and not value("completed_guard_expression")


def judgement_reason(adventure: Any, state: Any) -> str:
    """Why progress needs the Game Master's judgement right now; empty when it does not."""
    sequence = active_sequence(adventure, state)
    if sequence is None:
        return WIN_CONDITION if _judged_win_condition(adventure, state) else ""
    if has_open_soft_rules(sequence, state.entity_states):
        return SOFT_RULES
    if is_sequence_completed(state, sequence.get("id")):
        return ""
    return "" if HardRuleEvaluator.has_hard_rules(sequence) else CHAPTER_GOAL


def skips_interpreter(manager: Any) -> bool:
    """True when this scene description (arrival or prologue) works without Pass 1."""
    if not manager.arrival_narration or manager.adventure.is_adventure_generator:
        return False
    # The prologue follows no player action, so there is nothing to judge either.
    if not manager.current_user_message:
        return True
    return not judgement_reason(manager.adventure, manager.state)


async def apply_engine_event(
    manager: Any,
    game_event: GameEvent,
    user_msg: str,
    rule_violations: list[str],
    script_runner: Any,
) -> AsyncGenerator[str]:
    """Runs Pass 1.5 for an event the engine built itself, like for an interpreted one."""
    try:
        script_ctx = await manager._build_script_context() if script_runner.scripts else None
        async for event in run_guardrail_chain(
            manager, game_event, user_msg, rule_violations, script_ctx
        ):
            yield event
        if game_event.game_completed:
            await manager._finalize_session("completed", game_event.status_note)
        elif game_event.game_over:
            await manager._finalize_session("game_over", game_event.status_note or "Game over.")
    except GameOverError as error:
        await end_or_respawn(manager, error, game_event)
