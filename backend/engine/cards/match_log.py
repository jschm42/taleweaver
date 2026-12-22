"""What every rule needs to record: the duel's log, its random numbers, new ids and winner."""

from __future__ import annotations

import random
from typing import Optional

from backend.engine.cards.models import DuelSide, TurnPhase
from backend.engine.cards.state import DuelLogEntry, MatchState


def next_rng(state: MatchState) -> random.Random:
    """Return a deterministic RNG instance derived from ``state.seed`` and ``rng_step``."""
    rng = random.Random(f"{state.seed}:{state.rng_step}")
    state.rng_step += 1
    return rng


def append_log(
    state: MatchState,
    kind: str,
    text: str,
    side: Optional[DuelSide] = None,
    meta: Optional[dict[str, object]] = None,
) -> None:
    """Append a public event entry to the match log."""
    state.log.append(
        DuelLogEntry(
            round_number=state.round_number,
            side=side,
            kind=kind,
            text=text,
            meta=dict(meta or {}),
        )
    )


def allocate_uid(state: MatchState, prefix: str) -> str:
    uid = f"{prefix}_{state.next_uid}"
    state.next_uid += 1
    return uid


def check_victory(state: MatchState) -> bool:
    """Set ``winner`` and ``phase`` when either player's Vitality drops to 0 or below."""
    if state.phase is TurnPhase.FINISHED:
        return True
    p_vit = state.players[DuelSide.PLAYER].vitality
    o_vit = state.players[DuelSide.OPPONENT].vitality
    if o_vit <= 0 and p_vit > 0:
        state.winner = DuelSide.PLAYER
        state.phase = TurnPhase.FINISHED
        append_log(
            state,
            "finish",
            "You win the duel!",
            DuelSide.PLAYER,
            meta={"winner": DuelSide.PLAYER.value},
        )
        return True
    if p_vit <= 0:
        state.winner = DuelSide.OPPONENT
        state.phase = TurnPhase.FINISHED
        append_log(
            state,
            "finish",
            "Your opponent wins the duel!",
            DuelSide.OPPONENT,
            meta={"winner": DuelSide.OPPONENT.value},
        )
        return True
    return False
