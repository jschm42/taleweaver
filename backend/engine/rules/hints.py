"""Hints from Buzz: price list and the record of the hints a player bought.

A brief hint costs less XP than a detailed one. The hints of each chapter are kept in
``entity_states["__hints__"]`` (``{sequence_id: [{level, text}]}``, newest last), so the player
can hear the last one again for free and the next one goes further.
"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy.orm.attributes import flag_modified

HintLevel = Literal["brief", "detailed"]

HINT_COSTS: dict[HintLevel, int] = {"brief": 100, "detailed": 250}
HINTS_KEY = "__hints__"
MAX_HINTS_PER_CHAPTER = 5


def chapter_hints(state: Any, sequence_id: str) -> list[dict[str, str]]:
    """The hints bought in this chapter, oldest first."""
    record = (state.entity_states or {}).get(HINTS_KEY)
    hints = record.get(sequence_id) if isinstance(record, dict) else None
    return [h for h in hints if isinstance(h, dict)] if isinstance(hints, list) else []


def add_hint(state: Any, sequence_id: str, level: HintLevel, text: str) -> None:
    states = dict(state.entity_states or {})
    record = states.get(HINTS_KEY)
    hints = [*chapter_hints(state, sequence_id), {"level": level, "text": text}]
    states[HINTS_KEY] = {
        **(record if isinstance(record, dict) else {}),
        sequence_id: hints[-MAX_HINTS_PER_CHAPTER:],
    }
    state.entity_states = states
    flag_modified(state, "entity_states")
