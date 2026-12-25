"""The phases of the in-game day: dawn, day, dusk and night.

One definition for the prompt, the clock widget and the scene images. The adventure can move the
borders with ``time_config["day_phases"]`` (``{"dawn": "05:00", "day": ..., "dusk": ...,
"night": ...}``); missing or unusable values fall back to the defaults.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.engine.time.adapter import DEFAULT_TICKS_PER_DAY

DAWN, DAY, DUSK, NIGHT = "dawn", "day", "dusk", "night"
DAY_PHASES = (DAWN, DAY, DUSK, NIGHT)
DEFAULT_PHASE_STARTS: dict[str, int] = {DAWN: 300, DAY: 420, DUSK: 1080, NIGHT: 1200}
PHASES_KEY = "day_phases"

_CLOCK_TIME = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$")


def _minute(raw: Any) -> Optional[int]:
    match = _CLOCK_TIME.match(raw) if isinstance(raw, str) else None
    return int(match[1]) * 60 + int(match[2]) if match else None


def phase_starts(time_config: Any) -> dict[str, int]:
    """Start minute of each phase. The four must follow each other within one day."""
    raw = time_config.get(PHASES_KEY) if isinstance(time_config, dict) else None
    if not isinstance(raw, dict):
        return dict(DEFAULT_PHASE_STARTS)
    starts = {}
    for phase in DAY_PHASES:
        own = _minute(raw.get(phase))
        starts[phase] = DEFAULT_PHASE_STARTS[phase] if own is None else own
    offsets = [(starts[phase] - starts[DAWN]) % DEFAULT_TICKS_PER_DAY for phase in DAY_PHASES]
    in_order = all(earlier < later for earlier, later in zip(offsets, offsets[1:], strict=False))
    return starts if in_order else dict(DEFAULT_PHASE_STARTS)


def phase_at(minute_of_day: int, time_config: Any = None) -> str:
    starts = phase_starts(time_config)
    since_dawn = (minute_of_day - starts[DAWN]) % DEFAULT_TICKS_PER_DAY
    return [
        phase
        for phase in DAY_PHASES
        if (starts[phase] - starts[DAWN]) % DEFAULT_TICKS_PER_DAY <= since_dawn
    ][-1]
