"""TimeFormatAdapter: translates neutral internal integer ticks to/from adventure time formats.

All internal clock mechanics (elapsed_ticks, timers, travel_ticks, status effect intervals)
operate on neutral monotonic integer ticks. For ``calendar`` and ``relative`` modes, 1 tick = 1
minute (100% backward-compatible with legacy ``in_game_time`` values). For ``custom_units``
(e.g. Hourglasses = 60 Grains), this adapter converts between internal ticks and display/parser
representations at the UI, scripting, and GM prompt boundaries.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any, Optional, TypeGuard

logger = logging.getLogger(__name__)

DEFAULT_TICKS_PER_HOUR = 60
DEFAULT_TICKS_PER_DAY = 1440
DEFAULT_CUSTOM_TICKS_PER_UNIT = 60
DEFAULT_START_MINUTES_OF_DAY = 8 * 60

_DURATION_UNITS: dict[str, int] = {"w": 10080, "d": 1440, "h": 60, "m": 1, "t": 1}
_HOURS_MINUTES = re.compile(r"^\s*(\d+):([0-5]\d)\s*$")
_INTEGER_TEXT = re.compile(r"^-?\d+$")


def _is_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _cfg(time_config: Optional[dict[str, Any]]) -> dict[str, Any]:
    return time_config if isinstance(time_config, dict) else {}


def _pluralize(singular: str, explicit_plural: Any) -> str:
    if isinstance(explicit_plural, str) and explicit_plural.strip():
        return explicit_plural.strip()
    return singular if singular.endswith("s") else f"{singular}s"


def _format_number(value: float) -> str:
    rounded = round(float(value), 2)
    if rounded == 0:
        return "0"
    if float(rounded).is_integer():
        return str(int(rounded))
    return f"{rounded:g}"


def ticks_per_unit_of(
    time_system: str = "calendar", time_config: Optional[dict[str, Any]] = None
) -> int:
    """Returns atomic ticks per primary display unit for the configured time system."""
    cfg = _cfg(time_config)
    raw_tpu = cfg.get("ticks_per_unit")
    if _is_number(raw_tpu) and int(raw_tpu) >= 1:
        return int(raw_tpu)
    if time_system == "units":
        return 1
    return DEFAULT_CUSTOM_TICKS_PER_UNIT


def initial_ticks_of(
    time_system: str = "calendar", time_config: Optional[dict[str, Any]] = None
) -> int:
    """Returns the starting tick offset configured in ``time_config``."""
    cfg = _cfg(time_config)
    raw_initial_ticks = cfg.get("initial_ticks")
    if _is_number(raw_initial_ticks):
        return int(raw_initial_ticks)
    if time_system == "custom_units":
        raw_iv = cfg.get("initial_value")
        if _is_number(raw_iv):
            return round(float(raw_iv) * ticks_per_unit_of(time_system, cfg))
    return 0


def _uses_custom_units_display(time_system: str, cfg: dict[str, Any]) -> bool:
    if time_system == "custom_units":
        return True
    if time_system != "units":
        return False
    raw_tpu = cfg.get("ticks_per_unit")
    has_tpu = _is_number(raw_tpu) and int(raw_tpu) > 1
    has_sub = bool(str(cfg.get("sub_unit_name") or "").strip())
    mode = str(cfg.get("display_mode") or "").strip().lower()
    return has_tpu or has_sub or mode in ("mixed", "decimal")


def to_units(
    ticks: int | float,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> float:
    """Converts internal ticks into floating-point primary units."""
    tpu = ticks_per_unit_of(time_system, time_config)
    return float(ticks) / tpu


def units_to_ticks(
    units: int | float,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> int:
    """Converts primary units into rounded integer ticks."""
    tpu = ticks_per_unit_of(time_system, time_config)
    return round(float(units) * tpu)


def _skip_spaces(text: str, idx: int) -> int:
    while idx < len(text) and text[idx].isspace():
        idx += 1
    return idx


def _read_number_end(text: str, start: int) -> int:
    """End index for ``digits[.digits]`` starting at ``start``; returns ``start`` if invalid."""
    idx = start
    while idx < len(text) and text[idx].isdecimal():
        idx += 1
    if idx == start:
        return start
    if idx < len(text) and text[idx] == ".":
        after_dot = idx + 1
        while after_dot < len(text) and text[after_dot].isdecimal():
            after_dot += 1
        if after_dot == idx + 1:
            return start
        return after_dot
    return idx


def _unit_factor(
    unit_char: str, time_system: str, time_config: Optional[dict[str, Any]]
) -> Optional[int]:
    unit = unit_char.lower()
    if unit == "u":
        return ticks_per_unit_of(time_system, time_config)
    return _DURATION_UNITS.get(unit)


def _read_duration_token(
    text: str, idx: int, time_system: str, time_config: Optional[dict[str, Any]]
) -> tuple[int, int] | None:
    """``(ticks, next_idx)`` for one ``<number><unit>`` token at ``idx``, or None."""
    start = _skip_spaces(text, idx)
    end = _read_number_end(text, start)
    unit_at = _skip_spaces(text, end)
    if end == start or unit_at >= len(text):
        return None
    factor = _unit_factor(text[unit_at], time_system, time_config)
    if factor is None:
        return None
    raw_num = text[start:end]
    ticks = round(float(raw_num) * factor) if "." in raw_num else int(raw_num) * factor
    return ticks, unit_at + 1


def _parse_duration(
    text: str, time_system: str, time_config: Optional[dict[str, Any]]
) -> Optional[int]:
    """Sum of tokens like ``1w 2d 3h 30m 5t 1.5u``; hand-written scanner (no backtracking)."""
    idx = _skip_spaces(text, 0)
    total = 0
    matched = False
    while idx < len(text):
        token = _read_duration_token(text, idx, time_system, time_config)
        if token is None:
            return None
        total += token[0]
        idx = _skip_spaces(text, token[1])
        matched = True
    return total if matched else None


def parse_to_ticks(
    value: Any,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> Optional[int]:
    """Parses numbers or time expressions (``'90'``, ``'1h 30m'``, ``'5t'``, ``'1.5u'``, ``'1:30'``) to ticks."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value or "").strip()
    if not text:
        return None
    if _INTEGER_TEXT.fullmatch(text):
        return int(text)
    hours_minutes = _HOURS_MINUTES.match(text)
    if hours_minutes:
        return int(hours_minutes.group(1)) * DEFAULT_TICKS_PER_HOUR + int(hours_minutes.group(2))
    return _parse_duration(text, time_system, time_config)


def _format_custom_units(total_ticks: int, cfg: dict[str, Any]) -> str:
    tpu = ticks_per_unit_of("custom_units", cfg)
    unit_name = str(cfg.get("unit_name") or cfg.get("unit") or "Unit").strip() or "Unit"
    unit_plural = _pluralize(unit_name, cfg.get("unit_name_plural"))
    sub_name = str(cfg.get("sub_unit_name") or "Tick").strip() or "Tick"
    sub_plural = _pluralize(sub_name, cfg.get("sub_unit_plural"))
    mode = str(cfg.get("display_mode") or "mixed").strip().lower()

    sign = "-" if total_ticks < 0 else ""
    abs_ticks = abs(total_ticks)

    if mode == "decimal":
        val = round(abs_ticks / tpu, 2)
        label = unit_name if val == 1 else unit_plural
        return f"{sign}{_format_number(val)} {label}"

    whole, rem = divmod(abs_ticks, tpu)
    u_label = unit_name if whole == 1 else unit_plural
    s_label = sub_name if rem == 1 else sub_plural
    if whole == 0 and rem == 0:
        return f"0 {unit_plural}"
    if whole > 0 and rem == 0:
        return f"{sign}{whole} {u_label}"
    if whole == 0 and rem > 0:
        return f"{sign}{rem} {s_label}"
    return f"{sign}{whole} {u_label}, {rem} {s_label}"


def _format_legacy_units(ticks: int | float, cfg: dict[str, Any]) -> str:
    unit_name = str(cfg.get("unit_name") or cfg.get("unit") or "Units")
    raw_initial = cfg.get("initial_value", 0)
    numeric_initial = float(raw_initial) if _is_number(raw_initial) else 0.0
    if not _is_number(raw_initial) and raw_initial is not None:
        try:
            numeric_initial = float(raw_initial)
        except (TypeError, ValueError):
            numeric_initial = 0.0
    total_val = numeric_initial + float(ticks or 0)
    formatted_val = f"{int(total_val)}" if total_val.is_integer() else f"{total_val:g}"
    return f"{formatted_val} {unit_name}"


def _format_calendar(ticks: int | float, cfg: dict[str, Any]) -> str:
    effective_minutes = float(ticks or 0) + initial_ticks_of("calendar", cfg)
    if cfg.get("start_datetime"):
        try:
            raw_iso = str(cfg["start_datetime"]).strip().replace("Z", "+00:00")
            start_dt = datetime.fromisoformat(raw_iso)
            current_dt = start_dt + timedelta(minutes=effective_minutes)
            return current_dt.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OverflowError):
            logger.debug(
                "Invalid start_datetime %r; falling back to day clock.",
                cfg["start_datetime"],
            )

    day_label = cfg.get("day_label", "Day")
    try:
        initial_day = int(cfg.get("initial_day", 1))
    except (TypeError, ValueError):
        initial_day = 1
    base_minutes = DEFAULT_START_MINUTES_OF_DAY
    if cfg.get("start_time"):
        try:
            h, m = map(int, str(cfg["start_time"]).split(":"))
            base_minutes = h * 60 + m
        except (TypeError, ValueError):
            pass

    total_minutes = int(base_minutes + effective_minutes)
    days_passed = total_minutes // DEFAULT_TICKS_PER_DAY
    rem_minutes = total_minutes % DEFAULT_TICKS_PER_DAY
    current_hour = rem_minutes // DEFAULT_TICKS_PER_HOUR
    current_minute = rem_minutes % DEFAULT_TICKS_PER_HOUR

    if cfg.get("time_format") == "12h":
        h12 = current_hour % 12 or 12
        ampm = "PM" if current_hour >= 12 else "AM"
        return f"{day_label} {initial_day + days_passed}, {h12:02d}:{current_minute:02d} {ampm}"
    return f"{day_label} {initial_day + days_passed}, {current_hour:02d}:{current_minute:02d}"


def format_ticks(
    ticks: int | float,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """Formats elapsed ticks as a clock string in the adventure's configured time system."""
    cfg = _cfg(time_config)
    if _uses_custom_units_display(time_system, cfg):
        total = initial_ticks_of(time_system, cfg) + int(ticks or 0)
        return _format_custom_units(total, cfg)
    if time_system == "units":
        return _format_legacy_units(ticks, cfg)
    return _format_calendar(ticks, cfg)


def format_duration_ticks(
    delta_ticks: int | float,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """Formats a tick duration (without start offset), e.g. ``'2 h 30 min'`` or ``'1 Hourglass, 30 Grains'``."""
    cfg = _cfg(time_config)
    positive = max(0, int(delta_ticks or 0))
    if _uses_custom_units_display(time_system, cfg):
        return _format_custom_units(positive, cfg)
    if time_system == "units":
        unit_name = str(cfg.get("unit_name") or cfg.get("unit") or "Units")
        val = max(0.0, float(delta_ticks or 0))
        formatted = f"{int(val)}" if val.is_integer() else f"{val:g}"
        return f"{formatted} {unit_name}"
    if positive <= 0:
        return "0 min"
    days, rest = divmod(positive, DEFAULT_TICKS_PER_DAY)
    hours, mins = divmod(rest, DEFAULT_TICKS_PER_HOUR)
    parts = [
        f"{days} d" if days else "",
        f"{hours} h" if hours else "",
        f"{mins} min" if mins else "",
    ]
    return " ".join(part for part in parts if part)


def gm_time_scale_note(
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """Builds the Pass 1 TIME SCALE hint when the adventure uses non-calendar units."""
    cfg = _cfg(time_config)
    if _uses_custom_units_display(time_system, cfg):
        tpu = ticks_per_unit_of("custom_units", cfg)
        unit_name = str(cfg.get("unit_name") or cfg.get("unit") or "Unit").strip() or "Unit"
        unit_plural = _pluralize(unit_name, cfg.get("unit_name_plural"))
        sub_name = str(cfg.get("sub_unit_name") or "Tick").strip() or "Tick"
        sub_plural = _pluralize(sub_name, cfg.get("sub_unit_plural"))
        return (
            f"\nTIME SCALE: Time is measured in {unit_plural} (1 {unit_name} = {tpu} {sub_plural}). "
            "Use `extra_time_units` for prolonged actions (e.g. 0.5 or 2) and leave `extra_time_minutes` 0."
        )
    if time_system == "units":
        unit_name = str(cfg.get("unit_name") or cfg.get("unit") or "Units").strip() or "Units"
        return (
            f"\nTIME SCALE: Time is measured in {unit_name}. "
            "Use `extra_time_units` for prolonged actions and leave `extra_time_minutes` 0."
        )
    return ""


class TimeFormatAdapter:
    """Facade exposing static conversion, parsing, and formatting helpers."""

    ticks_per_unit = staticmethod(ticks_per_unit_of)
    to_units = staticmethod(to_units)
    units_to_ticks = staticmethod(units_to_ticks)
    parse_to_ticks = staticmethod(parse_to_ticks)
    format_ticks = staticmethod(format_ticks)
    format_duration = staticmethod(format_duration_ticks)
    gm_time_scale_note = staticmethod(gm_time_scale_note)
