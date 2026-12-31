"""The NPC ATTITUDE block in the CURRENT STATE of both passes (present NPCs only)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from backend.engine.attitudes.core import LABELS, attitude_of

_BEHAVIOUR = {
    -2: "refuses favours, distrusts every word",
    -1: "guarded, needs a good reason",
    0: "polite distance",
    1: "well-disposed, small favours come easily",
    2: "loyal, goes out of the way to help",
}
_MECHANICS_HINT = (
    "For a check aimed at one of them set its `npc_id`; do not make the level harder or easier "
    "because of the attitude, the engine counts it. Report in npc_reactions only a clear "
    "provocation (insult, threat, theft) or a real favour (help, gift, sacrifice) of the "
    "protagonist towards one of them. Most messages have none."
)


def _present(entity_states: Any, entities: Iterable[Any]) -> list[tuple[Any, int]]:
    rows = []
    for entity in entities:
        own = (entity_states or {}).get(entity.id) or {}
        value = attitude_of(entity_states, entity.id)
        if value is not None and not own.get("is_defeated") and not own.get("is_hidden"):
            rows.append((entity, value))
    return rows


def attitude_prompt_block(
    entity_states: Any, scene_entities: Iterable[Any], *, for_mechanics: bool
) -> str:
    """Empty when nobody present has an attitude."""
    rows = _present(entity_states, scene_entities)
    if not rows:
        return ""
    if for_mechanics:
        lines = [f"- {npc.name} ({npc.id}): {LABELS[value]}" for npc, value in rows]
        tail = "\n" + _MECHANICS_HINT
    else:
        lines = [f"- {npc.name}: {LABELS[value]} ({_BEHAVIOUR[value]})" for npc, value in rows]
        tail = ""
    return "\n\nNPC ATTITUDE (towards the protagonist):\n" + "\n".join(lines) + tail
