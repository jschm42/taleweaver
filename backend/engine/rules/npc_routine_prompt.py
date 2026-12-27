"""The narration's NPC ROUTINES block: what present characters do, where known others are.

Only characters that matter for the message are listed: those present, those the player's
message names and those a present character has a relation to. The place of an absent
character is the routine's, i.e. what people who know them would say, not a live position.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from backend.engine.conversations.relations import relations_of
from backend.engine.rules.npc_routines import current_place, read_routines, routine_record
from backend.engine.time.day_clock import DayMoment

MAX_ABSENT = 5
_MIN_NAME_PART = 3


def _is_named(npc: Any, message_words: set[str]) -> bool:
    """True when the message contains the ID or a significant part of the name."""
    parts = re.findall(r"\w+", str(npc.name or "").casefold())
    return str(npc.id).casefold() in message_words or any(
        part in message_words for part in parts if len(part) >= _MIN_NAME_PART
    )


def _present_line(npc: Any, place: Any) -> str:
    details = [place.activity, f"wearing {place.outfit}" if place.outfit else ""]
    text = ", ".join(d for d in details if d)
    until = f" (until {place.until})" if place.until else ""
    return f"- {npc.name}: {text}{until}" if text else ""


def _absent_line(npc: Any, place: Any, labels: Mapping[str, str]) -> str:
    label = labels.get(place.scene_id, place.scene_id)
    doing = f", {place.activity}" if place.activity else ""
    until = f" (until {place.until})" if place.until else ""
    return f"- {npc.name} is not here; usually at this hour: {label}{doing}{until}"


def routines_prompt_block(
    npcs: Iterable[Any],
    present: Iterable[Any],
    entity_states: Any,
    moment: DayMoment,
    elapsed: int,
    labels: Mapping[str, str],
    user_msg: str,
) -> str:
    """The block for ``npcs`` that follow their routine; empty when there is nothing to say."""
    data = read_routines(entity_states)
    present_rows = [p for p in present if str(p.entity_type or "").upper() == "NPC"]
    present_ids = {str(p.id).upper() for p in present_rows}
    related = {other for p in present_rows for other in relations_of(p, entity_states)}
    words = set(re.findall(r"\w+", str(user_msg or "").casefold()))
    here: list[str] = []
    away: list[str] = []
    for npc in npcs:
        npc_id = str(npc.id).upper()
        record = routine_record(data, npc_id)
        place = current_place(npc.metadata_json, record, moment, elapsed)
        if place is None or record.get("paused"):
            continue
        if npc_id in present_ids:
            # A character the story moved elsewhere is not doing its routine activity.
            if place.scene_id.upper() == str(npc.current_scene_id or "").upper():
                here.append(_present_line(npc, place))
        elif npc_id in related or _is_named(npc, words):
            away.append(_absent_line(npc, place, labels))
    lines = [line for line in here if line] + away[:MAX_ABSENT]
    if not lines:
        return ""
    return (
        "\n\nNPC ROUTINES (what characters do at this hour. Someone who knows an absent character "
        "may tell where they usually are; absent characters do not appear or speak):\n"
        + "\n".join(lines)
    )
