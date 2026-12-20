"""Moves whose effect needs one fighter as its target: one legal move per possible target."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Optional

from backend.engine.cards.models import AbilityBlock, DuelSide, EffectType, TargetType
from backend.engine.cards.state import DuelAction, MatchState

_AIMED_EFFECTS = {
    EffectType.DAMAGE,
    EffectType.HEAL,
    EffectType.MIGHT_MOD,
    EffectType.GRANT_KEYWORD,
    EffectType.RETURN_TO_HAND,
}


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
    """``move`` once per fighter it can aim at, or unchanged when there is nothing to choose."""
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
