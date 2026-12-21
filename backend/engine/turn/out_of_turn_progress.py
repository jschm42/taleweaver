"""Progress checks for state changes made outside the logic pass (dialog choices, scripts).

A regular turn evaluates side-quests, awards, sequence completion and the adventure's win/loss
guards when it applies the logic pass. State changed after that point would otherwise skip
them: a dialog that sets ``bomb_disarmed`` must still complete the chapter and win the
adventure, and an ``on_interact`` script that sets a quest variable must complete the quest
in the same turn, not one message later.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator
from backend.engine.rules.rule_engine import GameEvent
from backend.engine.scripting.context import ScriptMessage
from backend.engine.sessions.active_sequence import is_sequence_completed, ordered_sequences
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.campaign_continuation import (
    campaign_continues,
    take_to_be_continued_note,
)
from backend.engine.turn.quest_completion import (
    announce_completed_quests,
    hard_rule_quest_ids,
    mark_quests_completed,
)
from backend.engine.turn.sequence_hooks import (
    completed_since,
    open_sequence_id,
    run_sequence_transition_hooks,
)
from backend.engine.turn.turn_state_applier import TurnStateApplier

if TYPE_CHECKING:
    from backend.engine.turn.turn_manager import GameTurnManager

TERMINAL_STATUSES = frozenset({"completed", "game_over"})

# (guard field, condition field, resulting session status, fallback note); loss is checked first.
_END_GUARDS = (
    ("gameover_guard_expression", "gameover_condition", "game_over", "Defeat condition triggered."),
    ("completed_guard_expression", "completed_condition", "completed", "Victory achieved!"),
)


def session_ended(manager: GameTurnManager) -> bool:
    session = getattr(manager.state, "session", None)
    return bool(session and session.status in TERMINAL_STATUSES)


def _field(manager: GameTurnManager, name: str) -> str:
    raw = getattr(manager.state, name, None) or getattr(manager.adventure, name, None)
    return raw.strip() if isinstance(raw, str) else ""


async def _quests_and_awards(manager: GameTurnManager, script_context: Any) -> list[Any]:
    """Completes side-quests and grants awards whose hard rules hold now."""
    applier = getattr(manager, "state_applier", None) or TurnStateApplier(manager)
    messages: list[Any] = await applier._evaluate_deterministic_awards(GameEvent(), script_context)
    completed = mark_quests_completed(
        manager.state,
        hard_rule_quest_ids(manager.avatar, manager.state, script_context),
        game_id=manager.game_id,
    )
    messages.extend(announce_completed_quests(manager, completed))
    return messages


async def advance_sequences(manager: GameTurnManager, script_context: Any) -> list[Any]:
    """Completes or activates chapters and runs their hooks; the messages are already stored."""
    open_seq_id = open_sequence_id(manager.state)
    messages: list[Any] = AdventureLogic.evaluate_sequence_progress(
        adventure=manager.adventure,
        state=manager.state,
        avatar=manager.avatar,
        script_context=script_context,
    )
    if not messages:
        return []
    for message in messages:
        await manager._save_chat_message("system", message)
    messages.extend(
        await run_sequence_transition_hooks(
            manager,
            manager._save_chat_message,
            manager.adventure,
            completed_since(manager.state, open_seq_id),
            manager.state.active_sequence_id,
        )
    )
    return messages


def _ending(manager: GameTurnManager, script_context: Any) -> Optional[tuple[str, str]]:
    """(status, note) when a win/loss guard holds."""
    for guard_field, condition_field, status, fallback in _END_GUARDS:
        guard = _field(manager, guard_field)
        if not guard:
            continue
        met, _detail = HardRuleEvaluator.check_guard_expression(
            guard, manager.avatar, manager.state, script_context=script_context
        )
        if met:
            return status, _field(manager, condition_field) or fallback
    return None


def last_sequence_ends_adventure(adventure: Any, state: Any) -> bool:
    """All sequences are done and the adventure has no deterministic win guard of its own.

    With a ``completed_guard_expression`` only that guard (or ``tw.game.win``) ends the
    adventure: finishing the last chapter then just leaves the player in the world.
    """
    win_guard = getattr(state, "completed_guard_expression", None) or getattr(
        adventure, "completed_guard_expression", None
    )
    if isinstance(win_guard, str) and win_guard.strip():
        return False
    sequences = ordered_sequences(adventure)
    if not sequences:
        return False
    return state.active_sequence_id is None and all(
        is_sequence_completed(state, s.get("id")) for s in sequences
    )


async def apply_out_of_turn_progress(manager: GameTurnManager) -> tuple[list[Any], Optional[str]]:
    """Completes quests and awards, advances sequences and ends the adventure if a guard holds.

    Returns (messages to show, the terminal status the session reached or None).
    """
    if session_ended(manager):
        return [], None
    context = await manager._build_script_context()
    messages = await _quests_and_awards(manager, context)
    messages.extend(await advance_sequences(manager, context))
    ending = _ending(manager, await manager._build_script_context())
    if ending is not None:
        status, note = ending
        await manager._finalize_session(status, note)
        return messages, status
    if getattr(manager.state, "is_completed", False) is not True and not (
        last_sequence_ends_adventure(manager.adventure, manager.state)
    ):
        return messages, None
    if getattr(manager.state, "is_completed", False) is not True and await campaign_continues(
        manager.db, manager.state
    ):
        messages.extend(await _to_be_continued(manager))
        return messages, None
    status, note = "completed", "Victory achieved!"
    await manager._finalize_session(status, note)
    return messages, status


async def _to_be_continued(manager: GameTurnManager) -> list[Any]:
    """The one-time notice of a campaign whose next regions are not playable yet."""
    note = take_to_be_continued_note(manager.state)
    if note is None:
        return []
    await manager._save_chat_message("system", note)
    return [ScriptMessage(note, role="system")]
