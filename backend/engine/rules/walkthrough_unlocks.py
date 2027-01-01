"""Per-chapter walkthrough unlocks: whether the Play-Agent may read the current chapter's guide.

A detailed hint from Buzz (``turn/buzz_hint.py``) unlocks it. Unlocked sequence IDs live in
``entity_states["__walkthrough_revealed__"]``, so checkpoints save and restore them. Sessions
from before per-chapter unlocks carry ``is_walkthrough_revealed``; for them every chapter up to
the current one counts as unlocked. Later chapters are never shown.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.rules.sequence_walkthrough import (
    sequence_walkthrough_steps,
)
from backend.engine.sessions.active_sequence import defaults_to_first

REVEALED_KEY = "__walkthrough_revealed__"


def revealed_sequence_ids(state: Any) -> list[str]:
    raw = (state.entity_states or {}).get(REVEALED_KEY)
    return [str(i) for i in raw] if isinstance(raw, list) else []


def current_step(steps: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    return next((step for step in steps if step.get("is_current")), None)


def _is_revealed(state: Any, step: dict[str, Any], free: bool) -> bool:
    if free or getattr(state, "is_walkthrough_revealed", False):
        return True
    return step.get("sequence_id") in revealed_sequence_ids(state)


def mark_revealed(state: Any, sequence_id: str) -> None:
    states = dict(state.entity_states or {})
    revealed = revealed_sequence_ids(state)
    if sequence_id not in revealed:
        states[REVEALED_KEY] = [*revealed, sequence_id]
    state.entity_states = states
    flag_modified(state, "entity_states")


def walkthrough_status(adventure: Any, state: Any, free: bool = False) -> dict[str, Any]:
    """The current chapter's walkthrough step (``None`` without one) and whether it is unlocked.

    ``free`` (debug mode) treats it as unlocked.
    """
    steps = sequence_walkthrough_steps(
        getattr(adventure, "sequences", None),
        state.active_sequence_id,
        defaults_to_first(adventure, state),
    )
    current = current_step(steps)
    return {
        "current": current,
        "current_revealed": current is not None and _is_revealed(state, current, free),
    }
