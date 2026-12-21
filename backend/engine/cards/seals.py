"""Seals: the three slots of each side, playing and replacing a seal, and counting it down."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.effects import execute_ability
from backend.engine.cards.match_log import allocate_uid, append_log
from backend.engine.cards.models import MAX_SEALS, CardDefinition, DuelSide, Trigger
from backend.engine.cards.state import DuelAction, MatchState, PlayerMatchState, SealInstance


def slot_moves(pstate: PlayerMatchState, move: DuelAction) -> list[DuelAction]:
    """``move`` (playing a seal) as it is, or once per seal it can replace when no slot is free."""
    if len(pstate.seals) < MAX_SEALS:
        return [move]
    return [move.model_copy(update={"replace_uid": seal.uid}) for seal in pstate.seals]


def play_seal(
    state: MatchState,
    side: DuelSide,
    action: DuelAction,
    card: CardDefinition,
    paid: dict[str, Any],
) -> None:
    """Put a seal, whose card has left the hand, into a slot."""
    pstate = state.players[side]
    slot = _take_slot(state, side, action.replace_uid)
    seal = SealInstance(
        uid=allocate_uid(state, "s"),
        card_id=card.id,
        name=card.name,
        remaining_turns=card.duration,
        target_path=action.target_path,
    )
    pstate.seals.insert(slot, seal)
    append_log(
        state,
        "play",
        f"{side.value.capitalize()} plays seal {card.name} for {card.cost} Ember.",
        side,
        meta={
            "side": side.value,
            "card_id": card.id,
            "card_kind": "SEAL",
            "card_name": card.name,
            "uid": seal.uid,
            "remaining_turns": seal.remaining_turns,
            **paid,
        },
    )
    for ability in card.abilities:
        if ability.trigger is Trigger.ON_PLAY:
            execute_ability(
                state, side, ability, target_path=action.target_path, target_seal=action.target_seal
            )


def _take_slot(state: MatchState, side: DuelSide, replace_uid: Optional[str]) -> int:
    """The slot for a new seal. The seal it replaces goes to the discard pile without firing."""
    pstate = state.players[side]
    if len(pstate.seals) < MAX_SEALS:
        if replace_uid is not None:
            raise RuleViolationError("A seal is only replaced when all slots are taken.")
        return len(pstate.seals)
    slot = next((i for i, seal in enumerate(pstate.seals) if seal.uid == replace_uid), None)
    if slot is None:
        raise RuleViolationError(f"All {MAX_SEALS} seal slots are taken. Choose one to replace.")
    old = pstate.seals.pop(slot)
    pstate.discard.append(old.card_id)
    append_log(
        state,
        "seal_replace",
        f"{old.name} makes room for a new seal.",
        side,
        meta={"side": side.value, "uid": old.uid, "name": old.name},
    )
    return slot


def tick_seals(state: MatchState, side: DuelSide) -> None:
    """Count down the seals of ``side`` at the end of its turn."""
    pstate = state.players[side]
    remaining: list[SealInstance] = []
    for seal in pstate.seals:
        if seal.remaining_turns is None:
            remaining.append(seal)
            continue
        seal.remaining_turns -= 1
        if seal.remaining_turns > 0:
            remaining.append(seal)
            continue
        pstate.discard.append(seal.card_id)
        append_log(
            state,
            "seal_expire",
            f"{seal.name} fades away.",
            side,
            meta={"side": side.value, "uid": seal.uid, "name": seal.name},
        )
    pstate.seals = remaining


def lasting_seals(state: MatchState, side: DuelSide) -> int:
    """How many seals of ``side`` are still there after the current turn."""
    ends_now = state.active_side is side
    return sum(
        1 for seal in state.players[side].seals if not (ends_now and seal.remaining_turns == 1)
    )
