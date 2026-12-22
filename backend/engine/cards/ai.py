"""Deterministic heuristic AI opponent for Talewyrd (no LLM calls)."""

from __future__ import annotations

import random

from backend.engine.cards.attacks import find_target_path, strike_back_damage
from backend.engine.cards.dice_actions import attack_die_bonus
from backend.engine.cards.growth import reduce_hit
from backend.engine.cards.models import (
    BLOCK_REDUCTION,
    AiSkill,
    AiStyle,
    DuelSide,
    Keyword,
    TurnPhase,
    has_keyword,
    keyword_value,
)
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.seal_breaking import seal_threat
from backend.engine.cards.seals import lasting_seals
from backend.engine.cards.stance import will_attack
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState
from backend.engine.cards.temperament import Weights

MAX_ACTIONS_PER_TURN = 25
_BEAM_WIDTH = 5
_LIKELY_DIE_BONUS = 1
# The opponent may go elsewhere or remove the fighter by other means.
_BLOCK_TRUST = 0.7

STYLE_WEIGHTS: dict[AiStyle, Weights] = {
    AiStyle.AGGRESSIVE: {
        "my_vit": 1.4,
        "opp_vit": 2.8,
        "my_might": 2.0,
        "my_endurance": 1.0,
        "opp_might": 1.3,
        "opp_endurance": 1.0,
        "hand": 0.9,
        "ember": 0.3,
        "seals": 1.2,
    },
    AiStyle.CAUTIOUS: {
        "my_vit": 2.8,
        "opp_vit": 1.7,
        "my_might": 1.2,
        "my_endurance": 2.0,
        "opp_might": 2.2,
        "opp_endurance": 1.4,
        "hand": 1.3,
        "ember": 0.4,
        "seals": 1.8,
    },
    AiStyle.PLAYFUL: {
        "my_vit": 1.9,
        "opp_vit": 2.1,
        "my_might": 1.5,
        "my_endurance": 1.4,
        "opp_might": 1.5,
        "opp_endurance": 1.1,
        "hand": 1.5,
        "ember": 0.45,
        "seals": 2.2,
    },
}


def _fighter_bonus(keywords: list[str]) -> float:
    bonus = 0.0
    if has_keyword(keywords, Keyword.WARDEN):
        bonus += 1.2
    if has_keyword(keywords, Keyword.TOUGH):
        bonus += 1.0
    if has_keyword(keywords, Keyword.ECHO):
        bonus += 1.4
    if has_keyword(keywords, Keyword.BREAKTHROUGH):
        bonus += 0.8
    if has_keyword(keywords, Keyword.LUCKY):
        bonus += 1.0
    if has_keyword(keywords, Keyword.TWIN):
        bonus += 0.9
    if has_keyword(keywords, Keyword.RANGED):
        bonus += 1.2
    if has_keyword(keywords, Keyword.SOARING):
        bonus += 1.8
    if has_keyword(keywords, Keyword.SKYWATCH):
        bonus += 0.4
    bonus += 0.8 * keyword_value(keywords, Keyword.THORNS)
    bonus += 1.8 * keyword_value(keywords, Keyword.WALL)
    return bonus


def _hit_cost(fighter: FighterInstance, damage: int, weights: Weights) -> float:
    """What ``damage`` to an own fighter is worth, with the rest of the fighter when it falls."""
    if damage < fighter.endurance:
        return damage * weights["my_endurance"]
    might = fighter.might + fighter.might_bonus
    return (
        fighter.endurance * weights["my_endurance"]
        + might * weights["my_might"]
        + _fighter_bonus(fighter.keywords)
    )


def _attack_value(
    state: MatchState, side: DuelSide, fighter: FighterInstance, weights: Weights
) -> float:
    """What the planned attack of ``fighter`` will be worth when the turn ends."""
    if state.active_side is not side or not will_attack(fighter, state.round_number):
        return 0.0
    bonus = attack_die_bonus(fighter, state.players[side].rolled_dice)
    damage = max(0, fighter.might + fighter.might_bonus + bonus)
    enemy = side.other()
    path = find_target_path(state, enemy, fighter)
    target = state.players[enemy].paths[path] if path is not None else None
    if target is None:
        return damage * weights["opp_vit"]
    answer = strike_back_damage(fighter, target)
    hurt = reduce_hit(fighter, answer, state.round_number, is_attack=False).amount
    hurt += keyword_value(target.keywords, Keyword.THORNS)
    cost = _hit_cost(fighter, hurt, weights) if hurt else 0.0
    damage = reduce_hit(target, damage, state.round_number, is_attack=True).amount
    if damage < target.endurance:
        return damage * weights["opp_endurance"] - cost
    value = (
        target.endurance * weights["opp_endurance"]
        + (target.might + target.might_bonus) * weights["opp_might"]
        + _fighter_bonus(target.keywords)
    )
    if has_keyword(fighter.keywords, Keyword.BREAKTHROUGH):
        value += (damage - target.endurance) * weights["opp_vit"]
    return value - cost


def _block_value(
    state: MatchState, side: DuelSide, fighter: FighterInstance, weights: Weights
) -> float:
    """What a block saves when the opposite fighter attacks, most of all a fighter's life."""
    rival = state.players[side.other()].paths[fighter.path]
    if not fighter.blocking or rival is None:
        return 0.0
    if find_target_path(state, side, rival) != fighter.path:
        return 0.0
    threat = rival.might + rival.might_bonus
    if not has_keyword(rival.keywords, Keyword.SLUGGISH):
        threat += _LIKELY_DIE_BONUS
    # The hit comes next round, when Tough is fresh again; the block itself is weighed below.
    unblocked = fighter.model_copy(update={"blocking": False, "tough_used_round": 0})
    threat = reduce_hit(unblocked, max(0, threat), state.round_number, is_attack=True).amount
    value = min(BLOCK_REDUCTION, threat) * weights["my_endurance"]
    if threat - BLOCK_REDUCTION < fighter.endurance <= threat:
        might = fighter.might + fighter.might_bonus
        value += might * weights["my_might"] + _fighter_bonus(fighter.keywords)
    return value * _BLOCK_TRUST


def score_state(state: MatchState, side: DuelSide, weights: Weights) -> float:
    """Evaluate ``state`` from ``side``'s perspective using weighted heuristics."""
    if state.phase is TurnPhase.FINISHED:
        if state.winner is side:
            return 10000.0
        if state.winner is side.other():
            return -10000.0
        return 0.0
    w = weights
    me = state.players[side]
    opp = state.players[side.other()]

    my_might = sum((f.might + f.might_bonus) for f in me.paths if f)
    my_end = sum(f.endurance for f in me.paths if f)
    my_kw = sum(_fighter_bonus(f.keywords) for f in me.paths if f)
    opp_might = sum((f.might + f.might_bonus) for f in opp.paths if f)
    opp_end = sum(f.endurance for f in opp.paths if f)
    opp_kw = sum(_fighter_bonus(f.keywords) for f in opp.paths if f)

    attacks = sum(_attack_value(state, side, f, w) for f in me.paths if f)
    blocks = sum(_block_value(state, side, f, w) for f in me.paths if f)
    unassigned = sum(1 for d in me.rolled_dice if d.assigned_to is None)
    return (
        me.vitality * w["my_vit"]
        - opp.vitality * w["opp_vit"]
        + my_might * w["my_might"]
        + my_end * w["my_endurance"]
        + my_kw
        + attacks
        + blocks
        - opp_might * w["opp_might"]
        - opp_end * w["opp_endurance"]
        - opp_kw
        + len(me.hand) * w["hand"]
        + lasting_seals(state, side) * w["seals"]
        - seal_threat(state, side.other()) * w["seals"]
        + (me.ember * w["ember"] if state.active_side is side else 0.0)
        + (unassigned * 0.5 if state.active_side is side else 0.0)
    )


def _score_after_action(
    runner: DuelRunner,
    state: MatchState,
    action: DuelAction,
    side: DuelSide,
    weights: Weights,
) -> tuple[float, MatchState]:
    nxt = runner.apply_action(state, action)
    return score_state(nxt, side, weights), nxt


def _master_score(
    runner: DuelRunner,
    state: MatchState,
    first_action: DuelAction,
    side: DuelSide,
    weights: Weights,
) -> float:
    base_score, after_first = _score_after_action(runner, state, first_action, side, weights)
    if after_first.phase is TurnPhase.FINISHED or after_first.active_side is not side:
        return base_score
    follow_ups = runner.legal_actions(after_first)
    candidates = [a for a in follow_ups if a.kind != "reroll_die"][: _BEAM_WIDTH * 3]
    best = base_score
    for follow in candidates:
        s, _ = _score_after_action(runner, after_first, follow, side, weights)
        best = max(best, s)
    return best


def _is_worth_weighing(state: MatchState, action: DuelAction) -> bool:
    """Leaves out taking a block back, and replacing a seal that would still be there next turn."""
    if action.kind == "stop_block":
        return False
    if action.replace_uid is None:
        return True
    seals = state.players[state.active_side].seals
    return any(seal.uid == action.replace_uid and seal.remaining_turns == 1 for seal in seals)


def choose_action(
    state: MatchState,
    skill: AiSkill = AiSkill.ADEPT,
    style: AiStyle = AiStyle.AGGRESSIVE,
    runner: DuelRunner | None = None,
    weights: Weights | None = None,
) -> DuelAction:
    """Choose the next legal action for the active side; ``weights`` replace those of ``style``."""
    engine = runner or DuelRunner()
    values = weights or STYLE_WEIGHTS[style]
    side = state.active_side
    actions = [a for a in engine.legal_actions(state) if _is_worth_weighing(state, a)]
    if not actions:
        return DuelAction(kind="end_turn")
    if len(actions) == 1:
        return actions[0]

    scored: list[tuple[float, DuelAction, MatchState]] = []
    for action in actions:
        s, nxt = _score_after_action(engine, state, action, side, values)
        scored.append((s, action, nxt))
    scored.sort(key=lambda item: item[0], reverse=True)

    if skill is AiSkill.NOVICE:
        top = scored[:3]
        rng = random.Random(f"ai:{state.seed}:{state.rng_step}:{len(state.log)}")
        return rng.choice(top)[1]

    if skill is AiSkill.MASTER:
        shortlist = scored[:_BEAM_WIDTH]
        best_action = shortlist[0][1]
        best_val = -1e9
        for _, action, _ in shortlist:
            val = _master_score(engine, state, action, side, values)
            if val > best_val:
                best_val = val
                best_action = action
        return best_action

    return scored[0][1]


def run_opponent_turn(
    state: MatchState,
    skill: AiSkill = AiSkill.ADEPT,
    style: AiStyle = AiStyle.AGGRESSIVE,
    runner: DuelRunner | None = None,
    weights: Weights | None = None,
) -> MatchState:
    """Play out the active side's entire turn until control passes or match finishes."""
    engine = runner or DuelRunner()
    acting_side = state.active_side
    current = state
    for _ in range(MAX_ACTIONS_PER_TURN):
        if current.phase is TurnPhase.FINISHED or current.active_side is not acting_side:
            return current
        action = choose_action(current, skill=skill, style=style, runner=engine, weights=weights)
        current = engine.apply_action(current, action)
    if current.phase is not TurnPhase.FINISHED and current.active_side is acting_side:
        current = engine.apply_action(current, DuelAction(kind="end_turn"))
    return current
