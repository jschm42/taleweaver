"""Daily routines for scripts: ``tw.npcs.get(id).routine``.

``pause()`` keeps the NPC where it is, ``override(scene, until)`` sends it somewhere else for a
while and ``resume()`` returns it to its routine at once. Calls record ordered ops in
``changeset.routine_ops`` (replayed by every changeset applier with
``npc_routines.apply_routine_ops``) and are mirrored on the manager's local copy. The engine
moves the NPC with its next routine check, visibly when the player is present.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.npc_routines import (
    ROUTINES_STATE_KEY,
    DuePlace,
    apply_routine_op,
    current_place,
    read_routines,
    routine_of,
    routine_record,
)
from backend.engine.time.adapter import parse_to_ticks
from backend.engine.time.day_windows import MINUTES_PER_DAY, parse_clock


def until_tick(until: Any, now: int, minute_of_day: int) -> Optional[int]:
    """When an override ends, as elapsed time.

    ``"18:00"`` is the next time the clock shows that, other text (``"2h 30m"``) a duration
    from now, a number an elapsed time like ``tw.time.now + 90``. ``None`` = open end.
    """
    if until is None or isinstance(until, bool):
        return None
    if isinstance(until, (int, float)):
        return int(until)
    clock = parse_clock(until)
    if clock is not None:
        return now + ((clock - minute_of_day) % MINUTES_PER_DAY or MINUTES_PER_DAY)
    duration = parse_to_ticks(until)
    return None if duration is None else now + duration


class RoutineProxy:
    """The daily routine of one NPC."""

    def __init__(self, npc: Any) -> None:
        self._npc = npc

    def _record(self) -> dict[str, Any]:
        return routine_record(self._npc._entity_mgr.routine_data(), self._npc.id)

    def _metadata(self) -> Any:
        return self._npc._data.get("metadata_json")

    def _apply(self, op: str, **values: Any) -> None:
        manager = self._npc._entity_mgr
        if not self.exists:
            debug = getattr(manager, "debug", None)
            if callable(debug):
                debug(f"routine.{op} ignored: {self._npc.id} has no daily routine.")
            return
        entry = {"op": op, "npc_id": self._npc.id, **values}
        self._npc._changeset.routine_ops.append(entry)
        apply_routine_op(manager.routine_data(), entry)

    def _place(self) -> Optional[DuePlace]:
        time = getattr(self._npc._entity_mgr.routine_context, "time", None)
        if time is None or not self.exists:
            return None
        moment = time._day_moment()
        if moment is None:
            return None
        return current_place(self._metadata(), dict(self._record()), moment, time.now)

    @property
    def exists(self) -> bool:
        """True when the NPC has a daily routine."""
        return bool(routine_of(self._metadata()))

    @property
    def is_paused(self) -> bool:
        return self._record().get("paused") is True

    @property
    def scene_id(self) -> str:
        """Where the routine (or an override) puts the NPC now; "" without a routine."""
        place = self._place()
        return place.scene_id if place else ""

    @property
    def activity(self) -> str:
        """What the NPC does there now; "" when the routine names nothing."""
        place = self._place()
        return place.activity if place else ""

    def pause(self) -> None:
        """The NPC stays where it is until ``resume`` or ``override``."""
        self._apply("pause")

    def resume(self) -> None:
        """Ends a pause or override; the NPC returns to its routine."""
        self._apply("resume")

    def override(self, scene_id: str, until: Any = None, activity: str = "") -> None:
        """Sends the NPC to another scene until a time, or until its next window change."""
        time = getattr(self._npc._entity_mgr.routine_context, "time", None)
        moment = time._day_moment() if time is not None else None
        end = until_tick(until, time.now, moment.minute) if time and moment else None
        self._apply(
            "override", scene_id=str(scene_id or ""), until=end, activity=str(activity or "")
        )


class NPCRoutineMixin:
    """``npc.routine`` of ``NPCProxy``."""

    @property
    def routine(self) -> RoutineProxy:
        return RoutineProxy(self)


class NPCRoutineManagerMixin:
    """Holds the session's routine state copy and the context whose clock the proxies read."""

    routine_context: Any = None
    _routine_data: Optional[dict[str, Any]] = None

    def load_routines(self, store: Any, context: Any) -> None:
        self._routine_data = read_routines({ROUTINES_STATE_KEY: store})
        self.routine_context = context

    def routine_data(self) -> dict[str, Any]:
        if self._routine_data is None:
            self._routine_data = read_routines({})
        return self._routine_data
