"""Moves that aim at a fighter or at an enemy seal: one legal move per possible target."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Optional

from backend.engine.cards.models import AbilityBlock, DuelSide, EffectType, TargetType, Trigger
from backend.engine.cards.state import DuelAction, MatchState

_AIMED_EFFECTS = {
    EffectType.DAMAGE,
    EffectType.HEAL,
    EffectType.MIGHT_MOD,
    EffectType.GRANT_KEYWORD,
    EffectType.RETURN_TO_HAND,
    EffectType.DESTROY,
}
# The player chooses a seal only for what happens right away.
_IMMEDIATE = {Trigger.ON_PLAY, Trigger.ON_DIE_ASSIGNED, Trigger.ON_SACRIFICE}


def _target_side(abilities: Iterable[AbilityBlock], caster: DuelSide) -> Optional[DuelSide]:
    """The side of the fighter to choose; a move has one target, so the first effect decides."""
    for ability in abilities:
        if ability.effect not in _AIMED_EFFECTS:
            continue
        if ability.target is TargetType.ENEMY_FIGHTER:
            return caster.other()
        if ability.target is TargetType.ALLY_FIGHTER:
            return caster
    return None


def aimed_moves(
    state: MatchState, caster: DuelSide, move: DuelAction, abilities: Iterable[AbilityBlock]
) -> list[DuelAction]:
    """``move`` once per target it can aim at, or unchanged when there is nothing to choose."""
    blocks = list(abilities)
    return [
        aimed
        for move_at_seal in _seal_moves(state, caster, move, blocks)
        for aimed in _fighter_moves(state, caster, move_at_seal, blocks)
    ]


def _seal_moves(
    state: MatchState, caster: DuelSide, move: DuelAction, abilities: list[AbilityBlock]
) -> list[DuelAction]:
    breaks = any(
        ability.effect is EffectType.BREAK_SEAL and ability.trigger in _IMMEDIATE
        for ability in abilities
    )
    seals = state.players[caster.other()].seals if breaks else []
    if not seals:
        return [move]
    return [move.model_copy(update={"target_seal": seal.uid}) for seal in seals]


def _fighter_moves(
    state: MatchState, caster: DuelSide, move: DuelAction, abilities: list[AbilityBlock]
) -> list[DuelAction]:
    side = _target_side(abilities, caster)
    if side is None:
        return [move]
    paths = [fighter.path for fighter in state.players[side].paths if fighter]
    if side is caster and move.kind == "play_card" and move.path is not None:
        paths.append(move.path)  # The summoned fighter is an ally, too.
    if not paths:
        return [move]
    return [
        move.model_copy(update={"target_path": path, "target_side": side}) for path in sorted(paths)
    ]
