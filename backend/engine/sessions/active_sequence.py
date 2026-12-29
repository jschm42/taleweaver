"""Which sequence (chapter) of a session is active, and how that state is written.

``SessionState.active_sequence_id`` names the active sequence. Without one:

* ``linear`` progression reads the first chapter (sessions from before chapters were stored),
  unless a script cleared the chapter (``CLEARED_VAR`` in the script variables);
* ``dynamic`` progression has no active chapter.

Entering a scene is recorded by ``scene_entry.enter_scene`` (``PENDING_ENTRY_KEY``) and used up by
the next progress check, so an ``activation_scene_id`` reacts to entering the scene, not to being
in it. A chapter a script starts or clears after the entry wins over the activation scene.
An ``activation_guard_expression`` must also hold at that moment; scripts start any chapter.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Optional

from sqlalchemy.orm.attributes import flag_modified

logger = logging.getLogger(__name__)

SCRIPT_VARS_KEY = "__script_vars__"
CLEARED_VAR = "__sequence_cleared__"
PENDING_ENTRY_KEY = "__sequence_entry__"


def flag(obj: Any, *attributes: str) -> None:
    """flag_modified for ORM rows; plain test doubles have no instance state."""
    for attribute in attributes:
        try:
            flag_modified(obj, attribute)
        except Exception:
            logger.debug("Could not flag %s as modified on %r", attribute, type(obj).__name__)


def _norm(value: Any) -> str:
    return str(value or "").strip().upper()


# --- Reading ---------------------------------------------------------------------------


def progression_mode(adventure: Any) -> str:
    """Returns 'linear' or 'dynamic'."""
    mode = getattr(adventure, "sequence_progression_mode", None)
    if not mode and isinstance(adventure, dict):
        mode = adventure.get("sequence_progression_mode") or adventure.get("sequence_progression")
    if not mode:
        manifest = getattr(adventure, "original_manifest", None)
        if isinstance(manifest, dict):
            mode = manifest.get("sequence_progression_mode") or manifest.get("sequence_progression")
    cleaned = str(mode or "linear").strip().lower()
    return cleaned if cleaned in {"linear", "dynamic"} else "linear"


def ordered_sequences(adventure: Any) -> list[dict[str, Any]]:
    raw = getattr(adventure, "sequences", None) if adventure else None
    if not isinstance(raw, list):
        return []
    return sorted((s for s in raw if isinstance(s, dict)), key=lambda s: s.get("order", 1))


def _entity_states(state: Any) -> dict[str, Any]:
    states = getattr(state, "entity_states", None)
    return states if isinstance(states, dict) else {}


def _script_vars(state: Any) -> dict[str, Any]:
    script_vars = _entity_states(state).get(SCRIPT_VARS_KEY)
    return script_vars if isinstance(script_vars, dict) else {}


def is_sequence_completed(state: Any, sequence_id: Any) -> bool:
    clean = _norm(sequence_id)
    return bool(clean) and bool(_script_vars(state).get(f"__seq_completed_{clean}__", False))


def defaults_to_first(adventure: Any, state: Any) -> bool:
    """Whether a session without an active sequence id is in the first chapter."""
    return progression_mode(adventure) == "linear" and not _script_vars(state).get(CLEARED_VAR)


def active_sequence(adventure: Any, state: Any) -> Optional[dict[str, Any]]:
    """The active sequence, or None while no chapter is active."""
    sequences = ordered_sequences(adventure)
    active_id = _norm(getattr(state, "active_sequence_id", None))
    if active_id:
        return next((s for s in sequences if _norm(s.get("id")) == active_id), None)
    if sequences and defaults_to_first(adventure, state):
        return sequences[0]
    return None


def shown_sequence(adventure: Any, state: Any) -> Optional[dict[str, Any]]:
    """The chapter players see: the active one; linear progression shows the first chapter when
    the active one no longer exists (deleted in the editor)."""
    sequence = active_sequence(adventure, state)
    if sequence is None and defaults_to_first(adventure, state):
        return next(iter(ordered_sequences(adventure)), None)
    return sequence


def activation_guard(sequence: Optional[dict[str, Any]]) -> str:
    """The expression that must hold for an activation scene to start the sequence, or ""."""
    return str((sequence or {}).get("activation_guard_expression") or "").strip()


def sequences_for_scene(
    sequences: list[dict[str, Any]], scene_id: Any, state: Any = None
) -> list[dict[str, Any]]:
    """The uncompleted sequences that entering ``scene_id`` may activate; the first one whose
    activation guard holds starts.

    An active sequence with the same activation scene stays: empty, nothing changes.
    """
    target = _norm(scene_id)
    if not target:
        return []
    matches = [
        s
        for s in sequences
        if _norm(s.get("activation_scene_id")) == target
        and not is_sequence_completed(state, s.get("id"))
    ]
    active_id = _norm(getattr(state, "active_sequence_id", None))
    if any(_norm(s.get("id")) == active_id for s in matches):
        return []
    return matches


def sequence_for_scene(
    sequences: list[dict[str, Any]],
    scene_id: Any,
    state: Any,
    guard_holds: Callable[[str], bool],
) -> Optional[dict[str, Any]]:
    """The sequence that entering ``scene_id`` activates; a guard that fails skips its sequence."""
    for sequence in sequences_for_scene(sequences, scene_id, state):
        guard = activation_guard(sequence)
        if not guard or guard_holds(guard):
            return sequence
    return None


def waits_for_guard(sequences: list[dict[str, Any]], scene_id: Any, state: Any = None) -> bool:
    """Whether an activation guard decides which sequence entering ``scene_id`` activates."""
    return bool(activation_guard(next(iter(sequences_for_scene(sequences, scene_id, state)), None)))


def opening_sequence(adventure: Any, scene_id: Any) -> Optional[dict[str, Any]]:
    """The chapter a new session starts in: the first one (linear), or the one that the start
    scene activates (dynamic). A guarded chapter is left to ``start_guarded_opening``."""
    sequences = ordered_sequences(adventure)
    if progression_mode(adventure) == "dynamic":
        sequences = sequences_for_scene(sequences, scene_id)
    opening = next(iter(sequences), None)
    return None if opening_waits_for_guard(adventure, scene_id) else opening


def opening_waits_for_guard(adventure: Any, scene_id: Any) -> bool:
    """Whether the opening chapter depends on an activation guard (dynamic progression)."""
    return progression_mode(adventure) == "dynamic" and waits_for_guard(
        ordered_sequences(adventure), scene_id
    )


# --- Writing ---------------------------------------------------------------------------


def note_scene_entry(state: Any, scene_id: Any) -> None:
    """Remembers that the protagonist entered ``scene_id`` for the next progress check."""
    state.entity_states = {**_entity_states(state), PENDING_ENTRY_KEY: str(scene_id or "")}
    flag(state, "entity_states")


def take_scene_entry(state: Any) -> str:
    """The scene entered since the last progress check, or ""; it is used up."""
    states = _entity_states(state)
    if PENDING_ENTRY_KEY not in states:
        return ""
    scene_id = str(states[PENDING_ENTRY_KEY] or "")
    state.entity_states = {k: v for k, v in states.items() if k != PENDING_ENTRY_KEY}
    flag(state, "entity_states")
    return scene_id


def _set_script_var(state: Any, name: str, value: Any) -> None:
    script_vars = {k: v for k, v in _script_vars(state).items() if k != name}
    if value is not None:
        script_vars[name] = value
    state.entity_states = {**_entity_states(state), SCRIPT_VARS_KEY: script_vars}
    flag(state, "entity_states")


def record_sequence_completed(state: Any, sequence_id: Any) -> None:
    clean = _norm(sequence_id)
    if clean:
        _set_script_var(state, f"__seq_completed_{clean}__", True)


def activate_sequence(state: Any, sequence_id: Any, order: Any = 1) -> None:
    """Makes the sequence the active one; an earlier scene entry no longer counts."""
    state.active_sequence_id = sequence_id
    state.active_sequence_order = order
    flag(state, "active_sequence_id", "active_sequence_order")
    take_scene_entry(state)
    if CLEARED_VAR in _script_vars(state):
        _set_script_var(state, CLEARED_VAR, None)


def deactivate_sequence(state: Any, *, cleared: bool = False) -> None:
    """Leaves the session without an active sequence.

    ``cleared``: on purpose, so linear progression does not fall back to the first chapter.
    """
    state.active_sequence_id = None
    state.active_sequence_order = 0
    flag(state, "active_sequence_id", "active_sequence_order")
    if cleared:
        take_scene_entry(state)
        _set_script_var(state, CLEARED_VAR, True)
