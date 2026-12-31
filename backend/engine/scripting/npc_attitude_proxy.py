"""NPC attitude for scripts: ``npc.attitude``, ``npc.change_attitude(-1)``, ``npc.react()``.

Changes are recorded as absolute values in ``changeset.attitude_ops`` (replayed by every
changeset applier with ``attitudes.core.apply_attitude_ops``) and mirrored on the manager's
local copy, so a script reads its own changes back.
"""

from __future__ import annotations

from typing import Any

from backend.engine.attitudes.core import (
    ATTITUDES_KEY,
    LABELS,
    attitude_entry,
    attitude_of,
    authored_attitude,
    change_note,
    clamp,
    write_attitude,
)
from backend.engine.attitudes.reaction import (
    MEETING,
    charisma_modifier,
    reaction_direction,
    reaction_note,
    roll_reaction,
)
from backend.engine.scripting.gm_directions import clean_direction


class NPCAttitudeMixin:
    """Attitude of ``NPCProxy`` towards the protagonist (-2 hostile to 2 devoted)."""

    id: str
    _data: dict[str, Any]
    _changeset: Any
    _entity_mgr: Any

    def _attitude_states(self) -> dict[str, Any]:
        return getattr(self._entity_mgr, "attitude_states", None) or {}

    def _write_attitude(self, **fields: Any) -> None:
        name = str(self._data.get("name") or self.id)
        op = {"npc_id": self.id, "fields": {"name": name, **fields}}
        self._changeset.attitude_ops.append(op)
        states = self._attitude_states()
        write_attitude(states, self.id, **op["fields"])
        self._entity_mgr.attitude_states = states

    @property
    def attitude(self) -> int:
        """-2 hostile, -1 wary, 0 neutral, 1 friendly, 2 devoted."""
        value = attitude_of(self._attitude_states(), self.id)
        return (
            value if value is not None else authored_attitude(self._data.get("metadata_json")) or 0
        )

    @attitude.setter
    def attitude(self, value: int) -> None:
        self._write_attitude(value=clamp(int(value)))

    @property
    def attitude_label(self) -> str:
        return LABELS[self.attitude]

    def change_attitude(self, steps: int, reason: str = "") -> int:
        """Moves the attitude by ``steps`` and tells the player; returns the new value."""
        before = self.attitude
        after = clamp(before + int(steps))
        self._write_attitude(value=after)
        note = change_note(str(self._data.get("name") or self.id), before, after, str(reason or ""))
        if note:
            self._changeset.system_messages.append(note)
        return after

    def react(self, modifier: int = 0, reason: str = "") -> dict[str, Any]:
        """Rolls how the NPC reacts; the next narration shows it. Returns the result."""
        entry = attitude_entry(self._attitude_states(), self.id) or {}
        extra = int(modifier)
        if not entry.get("met"):
            extra += charisma_modifier(self._entity_mgr.hero_charisma())
        before = self.attitude
        reaction = roll_reaction(before, MEETING, extra)
        after = clamp(before + reaction.change)
        self._write_attitude(value=after, met=True)
        name = str(self._data.get("name") or self.id)
        notes = [reaction_note(name, reaction), change_note(name, before, after)]
        self._changeset.system_messages.extend(note for note in notes if note)
        self._changeset.gm_directions.append(
            clean_direction(reaction_direction(name, reaction, str(reason or "")))
        )
        return {**reaction.as_dict(), "attitude": after}


class NPCAttitudeManagerMixin:
    """Holds the session's attitude copy of ``tw.npcs``."""

    attitude_states: dict[str, Any] | None = None
    _hero: Any = None

    def load_attitudes(self, store: Any, hero: Any) -> None:
        """Seeds the local copy from ``entity_states["__attitudes__"]``."""
        self.attitude_states = {ATTITUDES_KEY: dict(store)} if isinstance(store, dict) else {}
        self._hero = hero

    def hero_charisma(self) -> int:
        return int(self._hero.get_stat("charisma", 10) or 10) if self._hero else 10
