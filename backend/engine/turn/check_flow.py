"""The check of a player message (Pass 1's ``requested_skill_checks``).

One check per message is rolled, shown and applied to the event before the guardrails run, so
they only see what the roll allows. The die is saved right away: when the turn breaks off, the
player's retry gets the same one.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from backend.engine.attitudes.core import attitude_bonus, attitude_npc_id, strain_attitude
from backend.engine.checks.authored import PlacedCheck, find_check
from backend.engine.checks.core import NARROW, CheckBonus, CheckOutcome, odds_for
from backend.engine.checks.gating import apply_outcome, reported_ids
from backend.engine.checks.hero import help_bonus, hero_attributes
from backend.engine.checks.messages import check_direction, check_message
from backend.engine.checks.spec import settle_bonuses, spec_bonuses
from backend.engine.checks.state import (
    has_failed,
    remember_failure,
    remember_success,
    roll_die,
    situation,
)
from backend.engine.features.rules import rule_mode
from backend.engine.features.settings import OFF, feature_state
from backend.engine.rules.rule_engine import SkillCheckRequest, SkillCheckResult
from backend.engine.scripting.gm_directions import store_gm_directions
from backend.engine.turn.open_turn import saved_die, store_die
from backend.engine.turn.turn_pass_flow import sse_system
from backend.engine.turn.turn_transaction import release_write_lock


async def _die(manager: Any) -> int:
    """The die of this turn, saved at once so that a retry does not roll again."""
    die = saved_die(manager.state)
    if die is None:
        die = roll_die(manager.state)
        store_die(manager.state, die)
        await release_write_lock(manager.db, manager.state, outcome_started=False)
    return die


async def _authored_bonuses(manager: Any, placed: PlacedCheck) -> tuple[CheckBonus, ...]:
    check = placed.check
    if any(bonus.get("if") for bonus in check["bonuses"]):
        check = settle_bonuses(check, await manager._build_script_context())
    return spec_bonuses(check)


async def _roll(
    manager: Any, event: Any, request: SkillCheckRequest, npc_id: str, placed: PlacedCheck | None
) -> CheckOutcome:
    state = manager.state
    attributes = hero_attributes(manager.adventure, state, manager.avatar)
    attitude = attitude_bonus(state.entity_states, npc_id)
    bonuses = (*help_bonus(manager.avatar, request.help_id), *attitude)
    if placed:
        bonuses = (*await _authored_bonuses(manager, placed), *bonuses)
    odds = odds_for(attributes, request.stat, request.difficulty, bonuses)
    scene = state.current_scene_id
    if placed:
        targets = {placed.key}
    else:
        targets = set(request.affects or ()) or reported_ids(event) - {str(scene or "").upper()}
        targets |= {npc_id} - {""}
    # A better or worse attitude makes a new attempt worthwhile.
    fingerprint = situation(state, manager.avatar, attributes, *(b.value for b in attitude))
    may_repeat = placed is not None and placed.check["retry"]
    if not may_repeat and has_failed(state, scene, odds.stat, targets, fingerprint):
        return CheckOutcome(odds, 0, request.reason, repeated=True)
    outcome = CheckOutcome(odds, await _die(manager), request.reason)
    if not outcome.success:
        remember_failure(state, scene, odds.stat, targets, fingerprint)
    return outcome


def _requested(manager: Any, event: Any) -> tuple[SkillCheckRequest | None, PlacedCheck | None]:
    """The first request; an authored check replaces what Pass 1 thought of stat and level."""
    requests = event.requested_skill_checks or []
    if not requests:
        return None, None
    request = requests[0]
    placed = find_check(getattr(manager, "open_checks", None) or [], request.check_id)
    if placed:
        check = placed.check
        request.stat, request.difficulty = check["stat"], check["difficulty"]
        request.reason = check["attempt"]
        request.npc_id = placed.npc_id or request.npc_id
    elif feature_state(getattr(manager.adventure, "features", None), "checks") == OFF:
        # The module only covers checks the Game Master comes up with.
        return None, None
    return request, placed


def _settle_authored(manager: Any, placed: PlacedCheck, outcome: CheckOutcome) -> None:
    """Notes the result for the scripts and hands the author's outcome to the narrator."""
    if outcome.repeated:
        return
    manager.rolled_check = (placed, outcome)
    directions = [placed.check["outcomes"].get(outcome.grade)]
    if outcome.success:
        remember_success(manager.state, placed.key)
        secret = placed.check["secret"]
        directions.append(f"Now this comes out: {secret}" if secret else None)
    states = dict(manager.state.entity_states or {})
    store_gm_directions(states, [text for text in directions if text])
    manager.state.entity_states = states


def _result(outcome: CheckOutcome, *, blocked: bool) -> SkillCheckResult:
    odds = outcome.odds
    return SkillCheckResult(
        stat=odds.stat,
        difficulty=odds.level,
        dc=odds.target,
        roll=outcome.die,
        modifier=odds.attribute,
        bonus=odds.bonus,
        total=outcome.total,
        grade=outcome.grade,
        success=outcome.success,
        reason=outcome.reason,
        repeated=outcome.repeated,
        blocked=blocked,
    )


async def resolve_requested_check(manager: Any, event: Any) -> AsyncGenerator[str]:
    """Rolls the first requested check and applies its outcome to the event."""
    request, placed = _requested(manager, event)
    if request is None:
        return
    npc_id = attitude_npc_id(manager.state.entity_states, request.npc_id)
    outcome = await _roll(manager, event, request, npc_id, placed)
    # Story adventures only narrate the result: their state changes never depended on dice.
    gated = rule_mode(manager.adventure) == "rpg"
    strained = ""
    if gated:
        if npc_id and outcome.grade == NARROW:
            strained = strain_attitude(manager.state, npc_id)
        apply_outcome(event, outcome, request.affects, paid=bool(strained))
    if placed:
        _settle_authored(manager, placed, outcome)
    event.skill_check_results = [_result(outcome, blocked=gated and not outcome.success)]
    for message in filter(None, (check_message(outcome), strained)):
        await manager._save_chat_message("system", message)
        yield sse_system(message)


def check_reminder(event: Any) -> str:
    """How Pass 2 has to narrate the roll; empty without one."""
    results = getattr(event, "skill_check_results", None) or []
    if not results:
        return ""
    result = results[0]
    text = f"CHECK RESULT: {check_direction(result.reason or result.stat, result.grade)}"
    if result.repeated:
        text += (
            " It is the same attempt as before under the same conditions: keep it to 1-2 sentences."
        )
    return text
