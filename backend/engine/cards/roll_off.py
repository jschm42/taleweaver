"""Who goes first: both sides roll a d6, the higher one begins, a tie is rolled again."""

from __future__ import annotations

import secrets
from typing import Final, NamedTuple

from backend.engine.cards.match_log import append_log
from backend.engine.cards.models import DuelSide
from backend.engine.cards.state import MatchState

_SIDES: Final = 6


class Throw(NamedTuple):
    """One roll of both sides."""

    player: int
    opponent: int


def roll_off() -> list[Throw]:
    """All throws up to the first one that is no tie."""
    throws: list[Throw] = []
    while not throws or throws[-1].player == throws[-1].opponent:
        throws.append(Throw(secrets.randbelow(_SIDES) + 1, secrets.randbelow(_SIDES) + 1))
    return throws


def roll_off_winner(throws: list[Throw]) -> DuelSide:
    last = throws[-1]
    return DuelSide.PLAYER if last.player > last.opponent else DuelSide.OPPONENT


def log_roll_off(state: MatchState, throws: list[Throw]) -> None:
    for throw in throws:
        again = " A tie, roll again." if throw.player == throw.opponent else ""
        append_log(
            state,
            "roll_off",
            f"Roll for the first turn: player {throw.player}, opponent {throw.opponent}.{again}",
            meta={"sides": _SIDES, "player": throw.player, "opponent": throw.opponent},
        )
