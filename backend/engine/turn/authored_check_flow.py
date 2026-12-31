"""Authored checks in a turn: which are open, and what a rolled one sets off."""

from __future__ import annotations

from typing import Any

from backend.engine.checks.authored import PlacedCheck, authored_checks_block, checks_in_reach
from backend.engine.checks.state import solved_checks
from backend.engine.features.rules import rule_mode
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.turn_pass_flow import sse_role_message


async def _open(manager: Any, in_reach: list[PlacedCheck]) -> list[PlacedCheck]:
    """Not solved yet, and the author's condition holds."""
    # Lazy import: switch_service depends on the scripting context module.
    from backend.engine.interaction.switch_service import SwitchService

    solved = solved_checks(manager.state.entity_states)
    waiting = [p for p in in_reach if p.key not in solved]
    if not any(p.check["guard_expression"] for p in waiting):
        return waiting
    context = await manager._build_script_context()
    return [
        p
        for p in waiting
        if not p.check["guard_expression"]
        or SwitchService.evaluate_gate_expression(p.check["guard_expression"], context)[0]
    ]


async def authored_check_blocks(
    manager: Any, scene: Any, exits: list[Any], visible: list[Any], all_entities: list[Any]
) -> tuple[str, str]:
    """The (mechanics, narration) blocks; remembers the open checks for this message's roll."""
    manager.open_checks = []
    manager.rolled_check = None
    if rule_mode(manager.adventure) != "rpg":
        return "", ""
    states = manager.state.entity_states or {}
    present = [e for e in visible if not (states.get(e.id) or {}).get("is_defeated")]
    carried_ids = {str(i.get("id")) for i in manager.avatar.inventory or [] if isinstance(i, dict)}
    present += [e for e in all_entities if str(e.id) in carried_ids and e not in present]
    in_reach = checks_in_reach(scene, exits, present)
    manager.open_checks = await _open(manager, in_reach)
    known = (states, manager.open_checks, in_reach, present)
    return (
        authored_checks_block(*known, for_mechanics=True),
        authored_checks_block(*known, for_mechanics=False),
    )


async def run_check_scripts(manager: Any, game_event: Any) -> list[str]:
    """Runs the script of the authored check rolled in this message (``check`` in scope)."""
    rolled = getattr(manager, "rolled_check", None)
    if not rolled:
        return []
    manager.rolled_check = None
    placed, outcome = rolled
    field = "on_success_script" if outcome.success else "on_failure_script"
    try:
        messages = await manager._execute_inline_script(
            placed.check[field], field, placed.key, {"check": outcome.as_dict()}
        )
    except GameOverError as error:
        await end_or_respawn(manager, error, game_event)
        return []
    return [sse_role_message(message) for message in messages]
