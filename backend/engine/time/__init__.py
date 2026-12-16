"""Neutral internal tick-based time model and Adventure TimeFormatAdapter."""

from backend.engine.time.adapter import (
    DEFAULT_CUSTOM_TICKS_PER_UNIT,
    DEFAULT_TICKS_PER_DAY,
    DEFAULT_TICKS_PER_HOUR,
    TimeFormatAdapter,
    format_duration_ticks,
    format_ticks,
    gm_time_scale_note,
    initial_ticks_of,
    parse_to_ticks,
    ticks_per_unit_of,
    to_units,
    units_to_ticks,
)

__all__ = [
    "DEFAULT_CUSTOM_TICKS_PER_UNIT",
    "DEFAULT_TICKS_PER_DAY",
    "DEFAULT_TICKS_PER_HOUR",
    "TimeFormatAdapter",
    "format_duration_ticks",
    "format_ticks",
    "gm_time_scale_note",
    "initial_ticks_of",
    "parse_to_ticks",
    "ticks_per_unit_of",
    "to_units",
    "units_to_ticks",
]
