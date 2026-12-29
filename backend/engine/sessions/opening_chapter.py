"""Start hooks of the chapter a new session opens with, run right after the init scripts."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.interaction.switch_service import SwitchService
from backend.engine.sessions.active_sequence import ordered_sequences, sequence_for_scene

START_SCRIPT = "on_start_sequence_script"
START_TEXT = "on_start_sequence_text"


def _text(sequence: Optional[dict[str, Any]], key: str) -> str:
    return str((sequence or {}).get(key) or "").strip()


def has_start_hooks(sequence: Optional[dict[str, Any]]) -> bool:
    return bool(_text(sequence, START_SCRIPT) or _text(sequence, START_TEXT))


def start_guarded_opening(context: Any, adventure: Any, scene_id: str) -> None:
    """Starts the chapter of the start scene whose activation guard holds after the init scripts.

    A chapter the init scripts started, ended or cleared themselves wins.
    """
    changes = context.changeset
    if context.sequences.get_active_id() or changes.sequence_cleared or changes.sequence_completed:
        return
    sequence = sequence_for_scene(
        ordered_sequences(adventure),
        scene_id,
        None,
        lambda guard: SwitchService.evaluate_gate_expression(guard, context)[0],
    )
    if sequence:
        context.sequences.start(sequence.get("id"))


def run_opening_hooks(runner: Any, context: Any) -> tuple[Optional[dict[str, Any]], list[str]]:
    """Runs the start script of the active chapter; returns (the opening chapter, start texts).

    The init scripts, and each start script, may start another chapter (or clear it), so the
    hooks run for whatever chapter is active until that settles.
    """
    texts: list[str] = []
    started: set[str] = set()
    while True:
        sequence = context.sequences.get_active()
        sequence_id = str((sequence or {}).get("id") or "")
        if sequence is None or sequence_id in started:
            return sequence, texts
        started.add(sequence_id)
        script = _text(sequence, START_SCRIPT)
        if script:
            scope = {"tw": context, "game": context}
            runner.execute_code(script, scope, script_id=f"on_start_sequence_{sequence_id or 1}")
        text = _text(sequence, START_TEXT)
        if text:
            texts.append(text)
