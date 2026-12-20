"""The fighters an effect hits."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.match_log import next_rng
from backend.engine.cards.models import AbilityBlock, DuelSide, TargetType
from backend.engine.cards.state import FighterInstance, MatchState


def _fighter_at_or_first(
    state: MatchState, side: DuelSide, *preferred: Optional[int]
) -> Optional[FighterInstance]:
    """The fighter on the first occupied of the ``preferred`` paths, else the leftmost one."""
    paths = state.players[side].paths
    for path in preferred:
        if path is not None and paths[path]:
            return paths[path]
    return next((f for f in paths if f), None)


def pick_fighter_target(
    state: MatchState,
    caster: DuelSide,
    target: TargetType,
    *,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
) -> tuple[DuelSide, Optional[FighterInstance]]:
    enemy = caster.other()
    result: tuple[DuelSide, Optional[FighterInstance]] = (enemy, None)
    if target is TargetType.SELF:
        result = (caster, source_fighter)
    elif target is TargetType.OPPOSITE_FIGHTER and source_fighter is not None:
        result = (enemy, state.players[enemy].paths[source_fighter.path])
    elif target is TargetType.ALLY_FIGHTER:
        result = (caster, _fighter_at_or_first(state, caster, target_path))
    elif target is TargetType.ENEMY_FIGHTER:
        # Effects nobody aims, such as those of an attack, prefer the fighter opposite.
        opposite = source_fighter.path if source_fighter else None
        result = (enemy, _fighter_at_or_first(state, enemy, target_path, opposite))
    elif target is TargetType.RANDOM_ENEMY_FIGHTER:
        alive = [f for f in state.players[enemy].paths if f]
        result = (enemy, next_rng(state).choice(alive) if alive else None)
    return result


def all_fighters(state: MatchState, side: DuelSide) -> list[FighterInstance]:
    return [f for f in state.players[side].paths if f is not None]


def fighter_targets(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
) -> list[tuple[DuelSide, FighterInstance]]:
    """All allied fighters, or the one fighter the ability aims at."""
    if ability.target is TargetType.ALL_ALLY_FIGHTERS:
        return [(caster, fighter) for fighter in all_fighters(state, caster)]
    side, fighter = pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    return [(side, fighter)] if fighter is not None else []
