"""The marker of a turn that is not finished yet (``entity_states["__open_turn__"]``).

A turn is committed in steps, so that no write transaction is open while a model answers
(``turn_transaction``). The marker records how far it got. When a turn breaks off (model error,
lost connection), the player's next message decides what happens with it:

* The same message again (the client's retry) continues the turn where it stopped. What the
  engine already applied is never applied a second time.
* Any other message leaves the applied outcome as it is. A message the engine had not judged yet
  is taken back.

Phases: ``received`` (Pass 1 has not decided anything), ``applying`` (parts of the outcome are
saved), ``narrating`` (the outcome is complete, only the narration is missing).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select

from backend.engine.rules.rule_engine import AdventureGeneratorToolIntent, GameEvent
from backend.models.chat import ChatMessage

OPEN_TURN_KEY = "__open_turn__"
RECEIVED = "received"
APPLYING = "applying"
NARRATING = "narrating"

# Flags of the turn manager the rest of the turn depends on.
_MANAGER_FLAGS = (
    "arrival_narration",
    "clock_tick_pending",
    "travel_events_pending",
    "clock_settled",
    "listen_requested",
)


def read_open_turn(state: Any) -> dict[str, Any] | None:
    entity_states = getattr(state, "entity_states", None)
    marker = entity_states.get(OPEN_TURN_KEY) if isinstance(entity_states, dict) else None
    return marker if isinstance(marker, dict) else None


def _write(state: Any, marker: dict[str, Any] | None) -> None:
    entity_states = dict(state.entity_states or {})
    entity_states.pop(OPEN_TURN_KEY, None)
    if marker is not None:
        entity_states[OPEN_TURN_KEY] = marker
    state.entity_states = entity_states


def _as_list(anchor: Any) -> list[Any] | None:
    return list(anchor) if anchor else None


def begin_open_turn(manager: Any, prompt: str, narration_only: bool) -> None:
    """Notes the turn whose LLM cycle starts now."""
    checkpoints = manager.checkpoints
    # A marker that is still here belongs to the turn this one retries: its die stays the same.
    die = saved_die(manager.state)
    _write(
        manager.state,
        {
            "message": manager.turn_input,
            "message_id": manager.player_message_id,
            "phase": RECEIVED,
            "prompt": prompt,
            "narration_only": narration_only,
            "action": getattr(manager, "current_user_message", ""),
            "flags": {name: bool(getattr(manager, name, False)) for name in _MANAGER_FLAGS},
            "turn_anchor": _as_list(manager._turn_anchor),
            "checkpoint_anchor": _as_list(checkpoints.anchor),
            "checkpoints": dict(checkpoints.pending),
            "npc_attacks": list(manager.pending_npc_attacks),
            "die": die,
        },
    )


def saved_die(state: Any) -> int | None:
    """The die already rolled for the check of this turn (``check_flow``)."""
    die = (read_open_turn(state) or {}).get("die")
    return die if isinstance(die, int) else None


def store_die(state: Any, die: int) -> None:
    marker = read_open_turn(state)
    if marker:
        _write(state, {**marker, "die": die})


def mark_applying(state: Any) -> None:
    """From here on a retry must not judge the message again: parts of its outcome are saved."""
    marker = read_open_turn(state)
    if marker and marker.get("phase") == RECEIVED:
        _write(state, {**marker, "phase": APPLYING})


def store_outcome(manager: Any, game_event: Any, **narration: Any) -> None:
    """Notes the finished outcome with everything the narration needs."""
    marker = read_open_turn(manager.state)
    if marker is None:
        return
    _write(
        manager.state,
        {
            **marker,
            "phase": NARRATING,
            "event": game_event.model_dump(mode="json") if game_event else None,
            "generator_event": isinstance(game_event, AdventureGeneratorToolIntent),
            "flags": {name: bool(getattr(manager, name, False)) for name in _MANAGER_FLAGS},
            "checkpoints": dict(manager.checkpoints.pending),
            "npc_attacks": list(manager.pending_npc_attacks),
            "narration": narration,
        },
    )


def stored_event(marker: dict[str, Any]) -> GameEvent | AdventureGeneratorToolIntent | None:
    data = marker.get("event")
    if data is None:
        return None
    model = AdventureGeneratorToolIntent if marker.get("generator_event") else GameEvent
    return model.model_validate(data)


def close_open_turn(state: Any) -> None:
    if read_open_turn(state) is not None:
        _write(state, None)


def without_open_turn(entity_states: Any) -> Any:
    """``entity_states`` for a save state: a restored game never continues a broken-off turn."""
    if not isinstance(entity_states, dict) or OPEN_TURN_KEY not in entity_states:
        return entity_states
    return {key: value for key, value in entity_states.items() if key != OPEN_TURN_KEY}


def is_retry(state: Any, message: str) -> bool:
    """Whether ``message`` is the player's retry of the turn that broke off."""
    marker = read_open_turn(state)
    return marker is not None and marker.get("message") == (message or "").strip()


async def _last_messages(manager: Any) -> Iterable[ChatMessage]:
    res = await manager.db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == manager.state.session_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(1)
    )
    return res.scalars().all()


async def _take_back_message(manager: Any, message_id: str) -> None:
    """Removes the unanswered message, unless the engine already reacted to it."""
    for message in await _last_messages(manager):
        if str(message.id) == message_id:
            await manager.db.delete(message)


async def _message_exists(manager: Any, message_id: str) -> bool:
    res = await manager.db.execute(select(ChatMessage.id).where(ChatMessage.id == message_id))
    return res.scalars().first() is not None


def _restore_bookkeeping(manager: Any, marker: dict[str, Any]) -> None:
    """The checkpoints and NPC attacks the broken-off turn still owes."""
    anchor = marker.get("checkpoint_anchor")
    if anchor:
        manager.checkpoints.anchor = tuple(anchor)
    manager.checkpoints.pending.update(marker.get("checkpoints") or {})
    manager.pending_npc_attacks.extend(marker.get("npc_attacks") or [])


async def settle_open_turn(manager: Any, message: str) -> dict[str, Any] | None:
    """Decides what happens with a broken-off turn; returns its marker when it continues."""
    marker = read_open_turn(manager.state)
    if marker is None:
        return None
    message_id = marker.get("message_id")
    if message_id and not await _message_exists(manager, message_id):
        # The message was deleted meanwhile: nothing left to continue.
        close_open_turn(manager.state)
        return None
    _restore_bookkeeping(manager, marker)
    if is_retry(manager.state, message):
        return marker
    if message_id and marker.get("phase") == RECEIVED:
        await _take_back_message(manager, message_id)
    close_open_turn(manager.state)
    return None


def restore_turn(manager: Any, marker: dict[str, Any]) -> None:
    """Puts the turn manager back to where the broken-off turn stopped."""
    for name, value in (marker.get("flags") or {}).items():
        if name in _MANAGER_FLAGS:
            setattr(manager, name, bool(value))
    manager.current_user_message = marker.get("action") or ""
    manager.player_message_id = marker.get("message_id")
    anchor = marker.get("turn_anchor")
    manager._turn_anchor = tuple(anchor) if anchor else None
