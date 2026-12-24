"""The attacks at the end of a turn: fighters that meet hurt each other at the same time."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.dice_actions import attack_die_bonus
from backend.engine.cards.effects import damage_fighter, land_hit, settle_hit, trigger_abilities
from backend.engine.cards.match_log import append_log, check_victory
from backend.engine.cards.models import (
    NUM_PATHS,
    DuelSide,
    Keyword,
    Trigger,
    TurnPhase,
    has_keyword,
    keyword_value,
)
from backend.engine.cards.stance import will_attack
from backend.engine.cards.state import FighterInstance, MatchState


def _can_stop(attacker: FighterInstance, defender: FighterInstance) -> bool:
    """Only fighters that fly themselves or watch the sky stop a soaring one."""
    if not has_keyword(attacker.keywords, Keyword.SOARING):
        return True
    return has_keyword(defender.keywords, Keyword.SOARING) or has_keyword(
        defender.keywords, Keyword.SKYWATCH
    )


def find_target_path(
    state: MatchState, defender: DuelSide, attacker: FighterInstance
) -> Optional[int]:
    """The path of the fighter an attack hits: opposite, else a Warden beside it; None = Vitality."""
    paths = state.players[defender].paths
    opposite = paths[attacker.path]
    if opposite is not None and _can_stop(attacker, opposite):
        return attacker.path
    for neighbor in (attacker.path - 1, attacker.path + 1):
        if not 0 <= neighbor < NUM_PATHS:
            continue
        warden = paths[neighbor]
        if warden is None or not has_keyword(warden.keywords, Keyword.WARDEN):
            continue
        if _can_stop(attacker, warden):
            return neighbor
    return None


def strike_back_damage(attacker: FighterInstance, target: FighterInstance) -> int:
    """An attacked fighter hits back with its Might, but cannot reach a ranged attacker."""
    if has_keyword(attacker.keywords, Keyword.RANGED):
        return 0
    return max(0, target.might + target.might_bonus)


def resolve_attacks(state: MatchState, side: DuelSide) -> None:
    enemy = side.other()
    pstate = state.players[side]
    for path in range(NUM_PATHS):
        fighter = pstate.paths[path]
        if fighter is None or not will_attack(fighter, state.round_number):
            continue
        planned = fighter.attack_die_index
        die = pstate.rolled_dice[planned] if planned is not None else None
        trigger_abilities(state, side, Trigger.ON_ATTACK, source_fighter=fighter, die=die)
        die_val = attack_die_bonus(fighter, pstate.rolled_dice)
        damage = max(0, fighter.might + fighter.might_bonus + die_val)
        fighter.attack_die_index = None
        if state.phase is TurnPhase.FINISHED:
            return
        if damage == 0 and die is None:
            continue
        _execute_fighter_attack(state, side, enemy, path, fighter, damage, die_val)


def _die_note(fighter: FighterInstance, die_val: int) -> str:
    """Where an attack got its damage from, when an attack die added to it.

    A 0-Might fighter with a die hits for 1, which the bare number in the log would hide: the
    chronicle names both parts (``strikes opponent Vitality for 1 (0 Might + 1 die).``).
    """
    if die_val <= 0:
        return ""
    return f" ({fighter.might + fighter.might_bonus} Might + {die_val} die)"


def _strike_fighter(
    state: MatchState, side: DuelSide, attacker: FighterInstance, path: int, damage: int
) -> None:
    """Both fighters hit at the same time, so both may fall; then the thorns of the target sting."""
    enemy = side.other()
    target = state.players[enemy].paths[path]
    if target is None:
        return
    thorns = keyword_value(target.keywords, Keyword.THORNS)
    breakthrough = has_keyword(attacker.keywords, Keyword.BREAKTHROUGH)
    strike_back = strike_back_damage(attacker, target)
    hits = [
        land_hit(state, enemy, path, damage, breakthrough=breakthrough, is_attack=True),
        land_hit(state, side, attacker.path, strike_back, struck_back_by=target.name),
    ]
    for hit in hits:
        if hit is not None and state.phase is not TurnPhase.FINISHED:
            settle_hit(state, hit)
    still_there = state.players[side].paths[attacker.path] is attacker
    if thorns and still_there and state.phase is not TurnPhase.FINISHED:
        damage_fighter(state, side, attacker.path, thorns, thorns=True)


def _execute_fighter_attack(
    state: MatchState,
    side: DuelSide,
    enemy: DuelSide,
    path: int,
    fighter: FighterInstance,
    damage: int,
    die_val: int,
) -> None:
    base_meta: dict[str, object] = {
        "attacker_side": side.value,
        "attacker_path": path,
        "attacker_uid": fighter.uid,
        "attacker_name": fighter.name,
        "target_side": enemy.value,
        "amount": damage,
        "die_value": die_val,
    }
    note = _die_note(fighter, die_val)
    target_path = find_target_path(state, enemy, fighter)
    if target_path == path:
        append_log(
            state,
            "attack",
            f"{fighter.name} attacks path {path + 1} for {damage}{note}.",
            side,
            meta={**base_meta, "target_path": path, "to_vitality": False},
        )
        _strike_fighter(state, side, fighter, path, damage)
        return
    if target_path is not None:
        append_log(
            state,
            "intercept",
            f"Warden intercepts on path {target_path + 1}!",
            enemy,
            meta={
                "warden_side": enemy.value,
                "warden_path": target_path,
                "attacked_path": path,
            },
        )
        append_log(
            state,
            "attack",
            f"{fighter.name} strikes the intercepting Warden for {damage}{note}.",
            side,
            meta={
                **base_meta,
                "target_path": target_path,
                "to_vitality": False,
                "intercepted": True,
            },
        )
        _strike_fighter(state, side, fighter, target_path, damage)
        return
    flown_over = state.players[enemy].paths[path]
    over = f" over {flown_over.name}" if flown_over is not None else ""
    state.players[enemy].vitality -= damage
    append_log(
        state,
        "attack",
        f"{fighter.name} strikes{over} at {enemy.value} Vitality for {damage}{note}."
        if over
        else f"{fighter.name} strikes {enemy.value} Vitality for {damage}{note}.",
        side,
        meta={
            **base_meta,
            "target_path": None,
            "to_vitality": True,
            "soaring": flown_over is not None,
            "vitality_after": state.players[enemy].vitality,
        },
    )
    check_victory(state)
