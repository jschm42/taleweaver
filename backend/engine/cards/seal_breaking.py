"""Breaking a seal of the other side."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.match_log import append_log
from backend.engine.cards.models import DuelSide
from backend.engine.cards.state import MatchState, SealInstance

# A permanent seal outlasts every duration a card may have.
_PERMANENT = 99


def _lifetime(seal: SealInstance) -> int:
    return _PERMANENT if seal.remaining_turns is None else seal.remaining_turns


def break_seal(state: MatchState, caster: DuelSide, uid: Optional[str]) -> None:
    """Discard the chosen enemy seal, or the one that lasts longest when nobody chose."""
    owner = caster.other()
    pstate = state.players[owner]
    if not pstate.seals:
        return
    chosen = next((seal for seal in pstate.seals if seal.uid == uid), None)
    seal = chosen or max(pstate.seals, key=_lifetime)
    pstate.seals.remove(seal)
    pstate.discard.append(seal.card_id)
    append_log(
        state,
        "seal_break",
        f"{seal.name} is broken.",
        owner,
        meta={"side": owner.value, "uid": seal.uid, "name": seal.name},
    )


def seal_threat(state: MatchState, side: DuelSide) -> float:
    """How much the seals of ``side`` are worth breaking: the longer they last, the more."""
    return sum(min(_lifetime(seal), 3) / 2 for seal in state.players[side].seals)
