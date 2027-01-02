"""The ``rest`` stream event: what the client's full-screen rest animation shows.

It is sent once the time has passed and before anything is narrated, so a refused rest plays
nothing and an interrupted one shows the time that really went by. Display only: a client that
ignores the event loses nothing.

Spec: docs/specs/resting.md.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from backend.engine.rules.day_phase import phase_starts
from backend.engine.rules.game_clock import session_time_config
from backend.engine.time.day_clock import DayMoment

REST_EVENT = "rest"


def _event(payload: dict[str, Any]) -> str:
    return f"event: {REST_EVENT}\ndata: {json.dumps(payload)}\n\n"


def rest_event(
    manager: Any,
    rest: Any,
    started: Optional[DayMoment],
    duration: str,
) -> str:
    """The event of a finished rest or time skip; ``started`` is ``None`` without a time of day."""
    config = session_time_config(manager.state, manager.adventure)
    return _event(
        {
            "ticks": -rest.passed if rest.is_rewind else rest.passed,
            "duration": duration,
            "start_minute": started.minute if started else None,
            "phase_starts": phase_starts(config) if started else None,
            "interrupted": rest.interrupted,
            "item_name": rest.source.name if rest.source else None,
        }
    )


def short_rest_event() -> str:
    """Bare ``/rest``: the Game Master judges it and the clock does not jump."""
    return _event(
        {
            "ticks": 0,
            "duration": "",
            "start_minute": None,
            "phase_starts": None,
            "interrupted": False,
            "item_name": None,
        }
    )
