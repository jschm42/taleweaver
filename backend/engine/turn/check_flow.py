"""The check of a player message (Pass 1's ``requested_skill_checks``).

One check per message is rolled, shown and applied to the event before the guardrails run, so
they only see what the roll allows. The die is saved right away: when the turn breaks off, the
player's retry gets the same one.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterable, Mapping
from typing import Any

from backend.engine.checks.core import BONUS_STEP, CheckBonus, CheckOutcome, odds_for
from backend.engine.checks.gating import apply_outcome, reported_ids
from backend.engine.checks.messages import check_message
from backend.engine.checks.state import has_failed, remember_failure, roll_die, situation
from backend.engine.features.rules import rule_mode
from backend.engine.rules.rule_engine import SkillCheckRequest, SkillCheckResult
from backend.engine.rules.stat_aggregator import calculate_total_stats
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.rules.talents import normalize_talents
from backend.engine.turn.open_turn import saved_die, store_die
from backend.engine.turn.turn_pass_flow import sse_system
from backend.engine.turn.turn_transaction import release_write_lock


def hero_attributes(manager: Any) -> dict[str, Any]:
    """The hero's effective attributes: equipment and status effects included."""
    catalog = get_status_catalog(manager.adventure, manager.state.entity_states)
    return calculate_total_stats(manager.avatar, status_catalog=catalog)


def _matching_name(entries: Iterable[Any], wanted: str) -> str:
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or entry.get("id") or "")
        if wanted in {str(entry.get("id") or "").strip().upper(), name.strip().upper()}:
            return name
    return ""


def help_bonus(avatar: Any, help_id: str | None) -> tuple[CheckBonus, ...]:
    """+2 for a carried item or an unlocked talent; anything else the model names is ignored."""
    wanted = str(help_id or "").strip().upper()
    if not wanted:
        return ()
    stats = avatar.stats if isinstance(avatar.stats, dict) else {}
    unlocked = set(stats.get("unlocked_talents") or [])
    talents = [t for t in normalize_talents(stats.get("talents")) if t["id"] in unlocked]
    name = _matching_name(avatar.inventory or [], wanted) or _matching_name(talents, wanted)
    return (CheckBonus(name, BONUS_STEP),) if name else ()


async def _die(manager: Any) -> int:
    """The die of this turn, saved at once so that a retry does not roll again."""
    die = saved_die(manager.state)
    if die is None:
        die = roll_die(manager.state)
        store_die(manager.state, die)
        await release_write_lock(manager.db, manager.state, outcome_started=False)
    return die


async def _roll(manager: Any, event: Any, request: SkillCheckRequest) -> CheckOutcome:
    state = manager.state
    attributes = hero_attributes(manager)
    bonuses = help_bonus(manager.avatar, request.help_id)
    odds = odds_for(attributes, request.stat, request.difficulty, bonuses)
    scene = state.current_scene_id
    targets = set(request.affects or ()) or reported_ids(event) - {str(scene or "").upper()}
    fingerprint = situation(state, manager.avatar, attributes)
    if has_failed(state, scene, odds.stat, targets, fingerprint):
        return CheckOutcome(odds, 0, request.reason, repeated=True)
    outcome = CheckOutcome(odds, await _die(manager), request.reason)
    if not outcome.success:
        remember_failure(state, scene, odds.stat, targets, fingerprint)
    return outcome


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
    requests = event.requested_skill_checks or []
    if not requests:
        return
    request = requests[0]
    outcome = await _roll(manager, event, request)
    # Story adventures only narrate the result: their state changes never depended on dice.
    gated = rule_mode(manager.adventure) == "rpg"
    if gated:
        apply_outcome(event, outcome, request.affects)
    event.skill_check_results = [_result(outcome, blocked=gated and not outcome.success)]
    message = check_message(outcome)
    await manager._save_chat_message("system", message)
    yield sse_system(message)


_GRADE_DIRECTIONS = {
    "critical": (
        "a brilliant success. The goal is reached and something small goes better than hoped "
        "(mood, style, a good impression; no extra items or rewards)."
    ),
    "success": "a success. The goal is reached.",
    "narrow": (
        "only just a success. The goal is reached, but it costs something: effort, noise, time "
        "or a small complication. Show that price."
    ),
    "failure": (
        "a FAILURE. The goal is NOT reached. Show what goes wrong and leave room for another way. "
        "Do not narrate even a partial success."
    ),
    "fumble": (
        "a FUMBLE. The goal is NOT reached and the attempt visibly makes things a little worse "
        "(embarrassment, noise, attention). Do not invent injuries, losses or deaths."
    ),
}


def check_reminder(event: Any) -> str:
    """How Pass 2 has to narrate the roll; empty without one."""
    results = getattr(event, "skill_check_results", None) or []
    if not results:
        return ""
    result = results[0]
    text = (
        f"CHECK RESULT: '{result.reason or result.stat}' is {_GRADE_DIRECTIONS[result.grade]} "
        "This was decided by the dice; never mention dice, numbers or attributes."
    )
    if result.repeated:
        text += (
            " It is the same attempt as before under the same conditions: keep it to 1-2 sentences."
        )
    return text
