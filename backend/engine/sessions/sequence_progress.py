"""Completes the active sequence (chapter): XP reward, next sequence or adventure completion."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.cutscenes.queue import queue_chapter_cutscene
from backend.engine.sessions.active_sequence import (
    activate_sequence,
    active_sequence,
    deactivate_sequence,
    flag,
    is_sequence_completed,
    note_scene_entry,
    ordered_sequences,
    progression_mode,
    record_sequence_completed,
    sequence_for_scene,
    take_scene_entry,
    waits_for_guard,
)
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState


def _queue_intro(state: SessionState, sequence: Any) -> None:
    """Queues the chapter's intro cut-scene (``start_cutscene_id``) before its start hook runs."""
    entity_states = dict(state.entity_states or {})
    if queue_chapter_cutscene(entity_states, sequence, front=True):
        state.entity_states = entity_states
        flag(state, "entity_states")


def _active_index(adventure: Any, sequences: list[dict[str, Any]], state: SessionState) -> int:
    active = active_sequence(adventure, state)
    return next((i for i, seq in enumerate(sequences) if seq is active), -1)


def _sequence_completed(
    seq: dict[str, Any],
    avatar: Avatar,
    state: SessionState,
    force_complete: bool,
    **evaluation_inputs: Any,
) -> bool:
    from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator

    if not HardRuleEvaluator.has_hard_rules(seq):
        return force_complete
    is_met, _ = HardRuleEvaluator.evaluate_hard_rules(seq, avatar, state, **evaluation_inputs)
    return is_met


def _award_completion(seq: dict[str, Any], index: int, avatar: Avatar) -> str:
    title = seq.get("title") or seq.get("id") or f"Chapter {index + 1}"
    xp_reward = int(seq.get("exp_reward") or 0)
    if xp_reward <= 0:
        return f"Sequence completed: {title}"
    avatar.exp = (getattr(avatar, "exp", 0) or 0) + xp_reward
    flag(avatar, "exp")
    return f"Sequence completed: {title} (+{xp_reward} XP)"


def _activate(state: SessionState, sequence: dict[str, Any], order: Any) -> list[str]:
    activate_sequence(state, sequence.get("id"), order)
    _queue_intro(state, sequence)
    return [f"New Sequence unlocked: {sequence.get('title') or sequence.get('id')}"]


def _advance(sequences: list[dict[str, Any]], index: int, state: SessionState) -> list[str]:
    """Linear progression: starts the chapter after ``index``, if there is one."""
    next_index = index + 1
    if next_index >= len(sequences):
        deactivate_sequence(state)
        return []
    next_seq = sequences[next_index]
    return _activate(state, next_seq, next_seq.get("order", next_index + 1))


def _activate_for_scene(
    sequences: list[dict[str, Any]],
    state: SessionState,
    scene_id: Any,
    avatar: Avatar,
    script_context: Optional[Any],
) -> list[str]:
    """Dynamic progression: starts the chapter that entering ``scene_id`` activates.

    It replaces a chapter that is still active; that one is not completed and can start again.
    """
    from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator

    def guard_holds(guard: str) -> bool:
        return HardRuleEvaluator.check_guard_expression(guard, avatar, state, script_context)[0]

    sequence = sequence_for_scene(sequences, scene_id, state, guard_holds)
    return _activate(state, sequence, sequence.get("order", 1)) if sequence else []


def _entered_scene(state: SessionState, new_scene_id: Optional[str]) -> str:
    """The scene entered since the last check: recorded on entry, or a move not applied yet."""
    entered = take_scene_entry(state)
    if not entered and new_scene_id and new_scene_id != getattr(state, "current_scene_id", None):
        return new_scene_id
    return entered


def evaluate_sequence_progress(
    adventure: Any,
    state: SessionState,
    avatar: Avatar,
    new_inventory_items: Optional[list[Any]] = None,
    new_scene_id: Optional[str] = None,
    updated_entities: Optional[list[Any]] = None,
    force_complete: bool = False,
    script_context: Optional[Any] = None,
    activate_scenes: bool = True,
) -> list[str]:
    """Evaluates whether current active sequence hard rules (or forced completion) are met.

    If conditions are met, awards XP to the avatar, advances state.active_sequence_id,
    and returns descriptive system messages. In dynamic progression, entering an
    ``activation_scene_id`` starts that sequence, also while another one is active, if its
    ``activation_guard_expression`` holds.

    ``activate_scenes=False`` leaves the activation to the next check, for callers that cannot
    run the start hooks of the new sequence.
    """
    # The final sequence stays active after it completed; evaluating it again would repeat its
    # completion message and XP on every snapshot load.
    if getattr(state, "is_completed", False) is True:
        return []
    sequences = ordered_sequences(adventure)
    dynamic = progression_mode(adventure) == "dynamic"
    index = _active_index(adventure, sequences, state)
    messages: list[str] = []

    if (
        index >= 0
        and not is_sequence_completed(state, sequences[index].get("id"))
        and _sequence_completed(
            sequences[index],
            avatar,
            state,
            force_complete,
            new_inventory_items=new_inventory_items,
            new_scene_id=new_scene_id,
            updated_entities=updated_entities,
            script_context=script_context,
        )
    ):
        record_sequence_completed(state, sequences[index].get("id"))
        messages.append(_award_completion(sequences[index], index, avatar))
        if not dynamic:
            return [*messages, *_advance(sequences, index, state)]
        deactivate_sequence(state)
        # A chapter that waits in the scene where this one ended starts right away.
        scene_id = new_scene_id or getattr(state, "current_scene_id", "")
        note_scene_entry(state, scene_id)
        if waits_for_guard(sequences, scene_id, state):
            # The guard may read what the end script sets, or this completion itself: neither is
            # in ``script_context`` yet. The next check decides.
            return messages

    if dynamic and activate_scenes:
        entered = _entered_scene(state, new_scene_id)
        messages.extend(_activate_for_scene(sequences, state, entered, avatar, script_context))
    return messages


async def _execute_script_or_text(
    script: Optional[str],
    text: Optional[str],
    hook_name: str,
    target_id: str,
    script_executor: Optional[Any],
    message_saver: Optional[Any],
) -> list[str]:
    messages: list[str] = []
    if script and script_executor:
        msgs = await script_executor(script, hook_name, target_id)
        messages.extend(msgs)
    if text:
        if message_saver:
            await message_saver("system", text)
        messages.append(text)
    return messages


def _resolve_sequence_index(
    adventure: Any,
    sequences: list[dict[str, Any]],
    target_id: Optional[str],
    state: SessionState,
) -> int:
    if target_id:
        norm = target_id.strip().upper()
        for i, s in enumerate(sequences):
            if str(s.get("id", "")).strip().upper() == norm:
                return i
    return _active_index(adventure, sequences, state)


async def _advance_and_trigger(
    sequences: list[dict[str, Any]],
    index: int,
    state: SessionState,
    script_executor: Optional[Any],
    message_saver: Optional[Any],
) -> list[str]:
    next_index = index + 1
    if next_index >= len(sequences):
        deactivate_sequence(state)
        return []

    next_seq = sequences[next_index]
    seq_id = next_seq.get("id")
    activate_sequence(state, seq_id, next_seq.get("order", next_index + 1))
    _queue_intro(state, next_seq)

    title = next_seq.get("title") or seq_id
    unlock_msg = f"New Sequence unlocked: {title}"
    if message_saver:
        await message_saver("system", unlock_msg)
    messages = [unlock_msg]

    hook_msgs = await _execute_script_or_text(
        next_seq.get("on_start_sequence_script"),
        next_seq.get("on_start_sequence_text"),
        "on_start_sequence",
        str(seq_id or f"seq_{next_index}"),
        script_executor,
        message_saver,
    )
    messages.extend(hook_msgs)
    return messages


async def _handle_sequence_completion(
    adventure: Any,
    sequences: list[dict[str, Any]],
    state: SessionState,
    avatar: Optional[Avatar],
    changeset: Any,
    script_executor: Optional[Any],
    message_saver: Optional[Any],
) -> list[str]:
    target_end_id = getattr(changeset, "sequence_end_id", None)
    idx = _resolve_sequence_index(adventure, sequences, target_end_id, state)
    if idx < 0:
        return []

    completed_seq = sequences[idx]
    messages: list[str] = []
    seq_id = str(completed_seq.get("id") or f"seq_{idx}")
    active_before = getattr(state, "active_sequence_id", None)

    record_sequence_completed(state, seq_id)

    hook_msgs = await _execute_script_or_text(
        completed_seq.get("on_end_sequence_script"),
        completed_seq.get("on_end_sequence_text"),
        "on_end_sequence",
        seq_id,
        script_executor,
        message_saver,
    )
    messages.extend(hook_msgs)

    if avatar:
        comp_msg = _award_completion(completed_seq, idx, avatar)
        if message_saver:
            await message_saver("system", comp_msg)
        messages.append(comp_msg)

    if progression_mode(adventure) == "dynamic":
        if getattr(state, "active_sequence_id", None) != active_before:
            return messages  # the end script started another chapter
        deactivate_sequence(state)
        # A chapter that waits in the scene where this one ended starts with the next check.
        note_scene_entry(state, getattr(state, "current_scene_id", ""))
        return messages
    if not getattr(changeset, "sequence_advance", True):
        deactivate_sequence(state, cleared=True)
        return messages

    adv_msgs = await _advance_and_trigger(sequences, idx, state, script_executor, message_saver)
    messages.extend(adv_msgs)
    return messages


async def _handle_sequence_start(
    sequences: list[dict[str, Any]],
    state: SessionState,
    target_id: str,
    script_executor: Optional[Any],
    message_saver: Optional[Any],
) -> list[str]:
    norm = target_id.strip().upper()
    matched = next(
        (s for s in sequences if str(s.get("id", "")).strip().upper() == norm),
        None,
    )
    new_id = matched.get("id", target_id) if matched else target_id
    order = matched.get("order", 1) if matched else 1
    activate_sequence(state, new_id, order)
    _queue_intro(state, matched)

    title = (matched.get("title") or new_id) if matched else new_id
    start_msg = f"Sequence started: {title}"
    if message_saver:
        await message_saver("system", start_msg)
    messages = [start_msg]

    if not matched:
        return messages

    hook_msgs = await _execute_script_or_text(
        matched.get("on_start_sequence_script"),
        matched.get("on_start_sequence_text"),
        "on_start_sequence",
        new_id,
        script_executor,
        message_saver,
    )
    messages.extend(hook_msgs)
    return messages


async def apply_sequence_changeset(
    adventure: Any,
    state: SessionState,
    avatar: Optional[Avatar],
    changeset: Any,
    script_executor: Optional[Any] = None,
    message_saver: Optional[Any] = None,
) -> list[str]:
    """Applies the sequence calls of a script changeset: end, then clear, then start."""
    has_completion = bool(
        getattr(changeset, "sequence_completed", False)
        or getattr(changeset, "sequence_end_id", None)
    )
    has_start = bool(getattr(changeset, "sequence_start_id", None))
    has_clear = getattr(changeset, "sequence_cleared", False) is True
    if not has_completion and not has_start and not has_clear:
        return []

    sequences = ordered_sequences(adventure)
    messages: list[str] = []

    if has_completion:
        end_msgs = await _handle_sequence_completion(
            adventure,
            sequences,
            state,
            avatar,
            changeset,
            script_executor,
            message_saver,
        )
        messages.extend(end_msgs)

    if has_clear:
        deactivate_sequence(state, cleared=True)

    if has_start:
        start_id = str(changeset.sequence_start_id)
        start_msgs = await _handle_sequence_start(
            sequences, state, start_id, script_executor, message_saver
        )
        messages.extend(start_msgs)

    return messages
