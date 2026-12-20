"""What a fighter does when the turn ends: attack its path, or block the next hit instead."""

from __future__ import annotations

from collections.abc import Callable

from backend.engine.cards.dice_actions import is_fighter_ready
from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.match_log import append_log
from backend.engine.cards.models import DuelSide, Keyword, has_keyword
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState


def will_attack(fighter: FighterInstance, round_number: int) -> bool:
    """Every ready fighter attacks unless it blocks; sluggish ones need an attack die."""
    if fighter.blocking:
        return False
    if fighter.attack_die_index is not None:
        return True
    if not is_fighter_ready(fighter, round_number):
        return False
    return not has_keyword(fighter.keywords, Keyword.SLUGGISH)


def _can_block(fighter: FighterInstance, round_number: int) -> bool:
    return (
        not fighter.blocking
        and fighter.attack_die_index is None
        and is_fighter_ready(fighter, round_number)
    )


def legal_stance_actions(state: MatchState, side: DuelSide) -> list[DuelAction]:
    actions: list[DuelAction] = []
    for fighter in state.players[side].paths:
        if fighter is None:
            continue
        if fighter.blocking:
            actions.append(DuelAction(kind="stop_block", path=fighter.path))
        elif _can_block(fighter, state.round_number):
            actions.append(DuelAction(kind="block", path=fighter.path))
    return actions


def end_blocks(state: MatchState, side: DuelSide) -> None:
    """A block holds until the next turn of its side begins."""
    for fighter in state.players[side].paths:
        if fighter is not None:
            fighter.blocking = False


def _fighter_on(state: MatchState, action: DuelAction) -> FighterInstance:
    paths = state.players[state.active_side].paths
    fighter = paths[action.path] if action.path is not None and action.path < len(paths) else None
    if fighter is None:
        raise RuleViolationError("No fighter stands on that path.")
    return fighter


def _set_stance(state: MatchState, fighter: FighterInstance, *, blocking: bool) -> None:
    fighter.blocking = blocking
    append_log(
        state,
        "block" if blocking else "stop_block",
        f"{fighter.name} {'blocks instead of attacking' if blocking else 'stops blocking'}.",
        state.active_side,
        meta={
            "side": state.active_side.value,
            "path": fighter.path,
            "fighter_uid": fighter.uid,
        },
    )


def _do_block(state: MatchState, action: DuelAction) -> None:
    fighter = _fighter_on(state, action)
    if not _can_block(fighter, state.round_number):
        raise RuleViolationError(f"{fighter.name} cannot block right now.")
    _set_stance(state, fighter, blocking=True)


def _do_stop_block(state: MatchState, action: DuelAction) -> None:
    fighter = _fighter_on(state, action)
    if not fighter.blocking:
        raise RuleViolationError(f"{fighter.name} is not blocking.")
    _set_stance(state, fighter, blocking=False)


STANCE_ACTION_HANDLERS: dict[str, Callable[[MatchState, DuelAction], None]] = {
    "block": _do_block,
    "stop_block": _do_stop_block,
}
