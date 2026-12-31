"""NPC reactions in a turn: first meetings, provocations and favours.

Runs after the interaction triggers and before the narration. At most one reaction is rolled per
message, and only where nothing is authored: an ``on_interact`` trigger, an open choice, a fight
or a check on the same NPC already say how the scene goes on.
"""

from __future__ import annotations

from typing import Any

from backend.engine.attitudes.core import (
    attitude_entry,
    attitudes_enabled,
    change_note,
    clamp,
    write_attitude,
)
from backend.engine.attitudes.reaction import (
    FAVOUR,
    MEETING,
    PROVOCATION,
    charisma_modifier,
    reaction_direction,
    reaction_note,
    roll_reaction,
)
from backend.engine.checks.hero import hero_attributes
from backend.engine.party.party_state import read_party
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.scripting.gm_directions import store_gm_directions
from backend.engine.turn.turn_pass_flow import sse_system

_ATTACK_ON_SIGHT = "ATTACK_ON_SIGHT"


def _checked_npc_ids(event: Any) -> set[str]:
    requests = getattr(event, "requested_skill_checks", None) or []
    return {str(r.npc_id).strip().upper() for r in requests[:1] if r.npc_id}


def _greets_by_script(runner: Any, npc: Any) -> bool:
    """The author already wrote what happens when the player turns to this NPC."""
    metadata = npc.metadata_json if isinstance(npc.metadata_json, dict) else {}
    if metadata.get("on_interact_script") or metadata.get("on_interact_text"):
        return True
    if metadata.get("attack_mode") == _ATTACK_ON_SIGHT:
        return True
    return any(
        script.get("trigger") == "on_interact"
        and str(script.get("target_id") or "").upper() == str(npc.id).upper()
        for script in getattr(runner, "scripts", None) or []
        if isinstance(script, dict)
    )


def _visit(manager: Any) -> str:
    """Where and when: the same kind of deed counts once per chapter and scene."""
    state = manager.state
    return f"{getattr(state, 'active_sequence_id', None) or '-'}|{state.current_scene_id}"


async def _present_npc(manager: Any, hint: Any) -> Any | None:
    npc = await manager._find_scene_npc_by_hint(str(hint or ""))
    states = manager.state.entity_states or {}
    if npc is None or attitude_entry(states, npc.id) is None or manager._is_npc_defeated(npc):
        return None
    return None if (states.get(npc.id) or {}).get("is_hidden") else npc


async def _reported(manager: Any, event: Any, checked: set[str]) -> tuple[Any, str, str] | None:
    """The first provocation or favour that still counts."""
    for report in getattr(event, "npc_reactions", None) or []:
        npc = await _present_npc(manager, report.npc_id)
        if npc is None or str(npc.id).upper() in checked:
            continue
        spent = (attitude_entry(manager.state.entity_states, npc.id) or {}).get("spent") or {}
        if spent.get(report.kind) != _visit(manager):
            return npc, report.kind, report.reason
    return None


async def _first_meeting(
    manager: Any, runner: Any, interacted_ids: list[str], checked: set[str]
) -> tuple[Any, str, str] | None:
    """Notes everybody the player turned to as met; the first new face reacts."""
    found = None
    for entity_id in interacted_ids:
        npc = await _present_npc(manager, entity_id)
        if npc is None:
            continue
        states = dict(manager.state.entity_states or {})
        if (attitude_entry(states, npc.id) or {}).get("met"):
            continue
        write_attitude(states, npc.id, met=True)
        manager.state.entity_states = states
        known = str(npc.id) in read_party(states).recruited
        if known or str(npc.id).upper() in checked or _greets_by_script(runner, npc):
            continue
        found = found or (npc, MEETING, "")
    return found


def _settle(manager: Any, npc: Any, kind: str, reason: str) -> list[str]:
    """Rolls, stores the result and returns the notes for the player."""
    states = dict(manager.state.entity_states or {})
    entry = attitude_entry(states, npc.id) or {}
    before = clamp(int(entry.get("value") or 0))
    extra = 0
    if kind == MEETING:
        attributes = hero_attributes(manager.adventure, manager.state, manager.avatar)
        extra = charisma_modifier(attributes.get("charisma"))
    reaction = roll_reaction(before, kind, extra)
    after = clamp(before + reaction.change)
    spent = dict(entry.get("spent") or {})
    if kind in (PROVOCATION, FAVOUR):
        spent[kind] = _visit(manager)
    write_attitude(states, npc.id, value=after, met=True, spent=spent)
    store_gm_directions(states, [reaction_direction(npc.name, reaction, reason)], [])
    manager.state.entity_states = states
    notes = [reaction_note(npc.name, reaction), change_note(npc.name, before, after)]
    return [note for note in notes if note]


async def settle_reactions(
    manager: Any, runner: Any, event: Any, interacted_ids: list[str]
) -> list[str]:
    """Rolls the NPC reaction of this message; returns its messages for the stream."""
    if manager.arrival_narration or not attitudes_enabled(manager.adventure):
        return []
    checked = _checked_npc_ids(event)
    met = await _first_meeting(manager, runner, interacted_ids, checked)
    if manager._is_combat_active() or pending_dialog(manager.state.entity_states):
        return []
    found = await _reported(manager, event, checked) or met
    if found is None:
        return []
    messages = []
    for note in _settle(manager, *found):
        await manager._save_chat_message("system", note)
        messages.append(sse_system(note))
    return messages
