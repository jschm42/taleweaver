"""Moves NPCs along their daily routines (rules: ``engine/rules/npc_routines.py``).

* ``seed_routines``: session start, places every NPC for the start time.
* ``prepare_routines``: before the narration of a player message. On arrival in a scene everybody
  is simply where the routine puts them. In a scene the player already is in, characters come in
  visibly, and one whose window ended is announced as leaving: the narration shows it, the move
  follows after the narration.
* ``settle_routines``: with the time events (after the narration tick, travel, fast travel,
  debug and script clock changes). Moves NPCs between scenes the player does not see and those
  announced as leaving.

Nothing moves during combat, while a choice is open or in a chapter with ``routines_paused``.
Missed moves are caught up afterwards because the due place is always computed from the clock.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.features.rules import are_routines_enabled
from backend.engine.party.follow import is_out_of_action, place_entity
from backend.engine.party.party_state import read_party
from backend.engine.rules.game_clock import get_elapsed_ticks, session_moment
from backend.engine.rules.npc_routines import (
    ROUTINES_PAUSED_KEY,
    ROUTINES_STATE_KEY,
    DuePlace,
    current_place,
    read_routines,
    routine_of,
    routine_record,
    stays_while_engaged,
)
from backend.engine.rules.pool_npc import in_play
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.time.day_clock import DayMoment
from backend.engine.turn.turn_context_helpers import find_active_sequence
from backend.models.world_entity import WorldEntity, WorldScene

logger = logging.getLogger(__name__)


def _scene_of(states: dict[str, Any], row: Any) -> str:
    entry = states.get(row.id)
    override = entry.get("current_scene_id") if isinstance(entry, dict) else None
    return str(override or row.current_scene_id or "")


def _is_absent(states: dict[str, Any], row: Any) -> bool:
    """Defeated and hidden characters have no routine."""
    entry = states.get(row.id) if isinstance(states.get(row.id), dict) else {}
    hidden = entry.get("is_hidden", getattr(row, "is_hidden", False))
    return bool(hidden) or is_out_of_action(states, row)


def follows_routine(states: dict[str, Any], row: Any) -> bool:
    """False for the active companion and for hidden or defeated NPCs."""
    companion = str(read_party(states).active_id or "").upper()
    return str(row.id).upper() != companion and not _is_absent(states, row)


@dataclass
class _DueNpc:
    row: Any
    record: dict[str, Any]
    place: DuePlace
    scene_id: str

    @property
    def name(self) -> str:
        return str(self.row.name or self.row.id)


class _RoutinePass:
    """One evaluation of all routines at the current time; ``store`` writes the result."""

    def __init__(self, state: Any, moment: DayMoment) -> None:
        self.state = state
        self.moment = moment
        self.states: dict[str, Any] = dict(state.entity_states or {})
        self.data = read_routines(self.states)
        self.player_scene = str(state.current_scene_id or "")

    def due(self, rows: Iterable[Any], scene_ids: dict[str, str]) -> list[_DueNpc]:
        """NPCs whose window changed since they were last placed."""
        found = [self._due_npc(row, scene_ids) for row in rows if follows_routine(self.states, row)]
        return [npc for npc in found if npc is not None]

    def _due_npc(self, row: Any, scene_ids: dict[str, str]) -> Optional[_DueNpc]:
        record = routine_record(self.data, row.id)
        scene_id = _scene_of(self.states, row)
        record.setdefault("home", str(row.current_scene_id or ""))
        record.setdefault("home_position", str(getattr(row, "spatial_position", None) or ""))
        if record.get("paused"):
            return None
        place = current_place(row.metadata_json, record, self.moment, get_elapsed_ticks(self.state))
        if place is None or place.key == record.get("key"):
            return None
        target = scene_ids.get(place.scene_id.upper())
        if target is None:
            logger.info("[Routines] %s: scene '%s' is not in this session", row.id, place.scene_id)
            return None
        if target == record["home"] and not place.position:
            place = replace(place, position=record["home_position"])
        return _DueNpc(row, record, replace(place, scene_id=target), scene_id)

    def move(self, npc: _DueNpc) -> None:
        npc.record["key"] = npc.place.key
        npc.record.pop("leaving", None)
        place_entity(self.states, npc.row, str(npc.row.id), npc.place.scene_id)
        npc.row.spatial_position = npc.place.position or None
        self.states[npc.row.id]["spatial_position"] = npc.place.position or None

    def store(self) -> None:
        self.states[ROUTINES_STATE_KEY] = self.data
        self.state.entity_states = self.states
        if hasattr(self.state, "_sa_instance_state"):
            flag_modified(self.state, "entity_states")


# --- Session start -------------------------------------------------------------------------


def seed_routines(
    state: Any, adventure: Any, template_entities: Iterable[Any], scene_ids: Iterable[str]
) -> None:
    """Places the NPCs for the start time; one the init script moved stays until its next change."""
    npcs = [e for e in in_play(template_entities) if e.entity_type == "NPC"]
    rows = [npc for npc in npcs if routine_of(npc.metadata_json)]
    moment = session_moment(state, adventure)
    if not rows or moment is None or not are_routines_enabled(adventure):
        return
    run = _RoutinePass(state, moment)
    for npc in run.due(rows, {str(s).upper(): str(s) for s in scene_ids}):
        npc.record["key"] = npc.place.key
        entry = dict(run.states.get(npc.row.id) or {})
        if "current_scene_id" not in entry:
            entry["current_scene_id"] = npc.place.scene_id
            entry["spatial_position"] = npc.place.position or None
            run.states[npc.row.id] = entry
    run.store()


# --- Turn ----------------------------------------------------------------------------------


def _is_blocked(manager: Any) -> bool:
    if pending_dialog(manager.state.entity_states) or manager._has_combat_phase():
        return True
    sequence = find_active_sequence(manager.adventure, manager.state)
    return isinstance(sequence, dict) and sequence.get(ROUTINES_PAUSED_KEY) is True


async def _routine_rows(manager: Any) -> list[WorldEntity]:
    res = await manager.db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == manager.state.session_id, WorldEntity.entity_type == "NPC"
        )
    )
    return [row for row in res.scalars().all() if routine_of(row.metadata_json)]


async def _scene_labels(manager: Any) -> dict[str, str]:
    res = await manager.db.execute(
        select(WorldScene.id, WorldScene.label).where(
            WorldScene.session_id == manager.state.session_id
        )
    )
    return {str(scene_id): str(label or scene_id) for scene_id, label in res.all()}


async def _open_pass(manager: Any) -> Optional[tuple[_RoutinePass, list[_DueNpc], dict[str, str]]]:
    adventure = getattr(manager, "adventure", None)
    if not are_routines_enabled(adventure):
        return None
    moment = session_moment(manager.state, adventure)
    if moment is None or _is_blocked(manager):
        return None
    rows = await _routine_rows(manager)
    if not rows:
        return None
    labels = await _scene_labels(manager)
    run = _RoutinePass(manager.state, moment)
    return run, run.due(rows, {scene_id.upper(): scene_id for scene_id in labels}), labels


def forget_routine_scene(state: Any) -> None:
    """After a time skip the next narration treats the scene like a new arrival.

    Everybody is then simply where the routine puts them, instead of taking their leave for a
    window that began hours ago.
    """
    states = dict(state.entity_states or {})
    if ROUTINES_STATE_KEY not in states:
        return
    data = read_routines(states)
    data.pop("scene", None)
    states[ROUTINES_STATE_KEY] = data
    state.entity_states = states


async def settle_routines(manager: Any) -> None:
    """Moves due NPCs the player does not see, and those announced as leaving."""
    opened = await _open_pass(manager)
    if opened is None:
        return
    run, due, _labels = opened
    for npc in due:
        here, coming = npc.scene_id == run.player_scene, npc.place.scene_id == run.player_scene
        if here == coming and not here or here and (coming or npc.record.get("leaving")):
            run.move(npc)
    run.store()


def _doing(place: DuePlace) -> str:
    return f" ({place.activity})" if place.activity else ""


def _visible_change(
    run: _RoutinePass, npc: _DueNpc, engaged: set[str], labels: dict[str, str]
) -> str:
    """Handles one due NPC in or into the player's scene; returns the narration reminder."""
    if npc.place.scene_id == run.player_scene:
        was_here = npc.scene_id == run.player_scene
        run.move(npc)
        return "" if was_here else f"{npc.name} arrives in this scene now{_doing(npc.place)}."
    if str(npc.row.id).upper() in engaged and stays_while_engaged(npc.row.metadata_json):
        npc.record.pop("leaving", None)
        return ""
    npc.record["leaving"] = True
    target = labels.get(npc.place.scene_id, npc.place.scene_id)
    return (
        f"{npc.name} has to leave for {target} now{_doing(npc.place)}. Let them take their leave "
        "in character and go by the end of this narration."
    )


async def prepare_routines(manager: Any, interacted_ids: Iterable[Any]) -> list[str]:
    """Routine changes of this message; returns one-time reminders for the narration."""
    opened = await _open_pass(manager)
    if opened is None:
        return []
    run, due, labels = opened
    arrival = run.data.get("scene") != run.player_scene
    run.data["scene"] = run.player_scene
    engaged = {str(i).upper() for i in interacted_ids or []}
    notes: list[str] = []
    for npc in due:
        if arrival or run.player_scene not in (npc.scene_id, npc.place.scene_id):
            run.move(npc)
            continue
        notes.append(_visible_change(run, npc, engaged, labels))
    run.store()
    return [note for note in notes if note]
