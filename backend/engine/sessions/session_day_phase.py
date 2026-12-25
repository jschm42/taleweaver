"""The phase of the day a session is in (for the prompt, the clock widget and scene images)."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.features.rules import is_clock_running
from backend.engine.rules.day_phase import phase_at
from backend.engine.rules.game_clock import session_moment, session_time_config


def session_day_phase(state: Any, adventure: Any) -> Optional[str]:
    """``None`` without a running clock or in a time system without days."""
    if adventure is None or not is_clock_running(adventure):
        return None
    moment = session_moment(state, adventure)
    if moment is None:
        return None
    return phase_at(moment.minute, session_time_config(state, adventure))
