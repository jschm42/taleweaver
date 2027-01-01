"""Resting rules an author can set: for the whole adventure and for one TIME_SKIP item.

* ``time_config["resting"]`` (adventure, copied into the session like the other time settings):
  ``enabled``, ``command_enabled`` (``/rest`` and the Rest card), ``min_duration`` /
  ``max_duration`` of ``/rest`` and ``effects``.
* ``metadata_json["time_skip"]`` (an item of type ``TIME_SKIP``: a bed, a shady tree, an hourglass):
  ``options`` (ready-made durations), ``free_choice`` within ``min_duration`` to ``max_duration``
  and its own ``effects`` (``None`` = those of the adventure).

Durations are stored as the author wrote them (``6h``, ``until morning``, ``-2h``) because what
they mean depends on the adventure's time system; :func:`parse_skip` reads them. Negative ones
turn the clock back. Spec: docs/specs/resting.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from backend.engine.rules.game_clock import (
    session_moment,
    session_time_config,
    session_time_system,
)
from backend.engine.rules.rest_time import (
    MAX_REST_UNITS,
    can_rest,
    parse_duration,
    parse_rest,
    rest_unit_ticks,
)
from backend.engine.rules.status_effects import normalize_id_list
from backend.engine.time.day_clock import DayMoment

RESTING_KEY = "resting"
TIME_SKIP_TYPE = "TIME_SKIP"
TIME_SKIP_KEY = "time_skip"

MAX_OPTIONS = 12
LABEL_MAX_LEN = 60
DURATION_MAX_LEN = 30
# A jump of an item, forward or back: one month of hours (or units).
MAX_SKIP_UNITS = 24 * 31
DEFAULT_MIN_DURATION = "30m"
DEFAULT_MAX_DURATION = "24h"
RECOVERY_KEYS = ("hp", "stamina", "mana")
_STEPS = (60, 30, 15, 10, 5)


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value if value is not None else "").split())[:limit]


def _percent(value: Any) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return 0


def normalize_effects(raw: Any) -> Optional[dict[str, Any]]:
    """What a rest does; ``None`` when ``raw`` is no mapping (nothing configured)."""
    if not isinstance(raw, Mapping):
        return None
    return {
        # Share of the maximum restored per hour (or unit) of rest.
        **{f"{key}_per_hour": _percent(raw.get(f"{key}_per_hour")) for key in RECOVERY_KEYS},
        "apply_status_effects": normalize_id_list(raw.get("apply_status_effects")),
        "cure_status_effects": normalize_id_list(raw.get("cure_status_effects")),
        # Status effects only change after a rest of at least this length.
        "min_duration": _text(raw.get("min_duration"), DURATION_MAX_LEN),
    }


@dataclass(frozen=True)
class RestSettings:
    enabled: bool
    command_enabled: bool
    min_duration: str
    max_duration: str
    effects: Optional[dict[str, Any]]


def rest_settings(time_config: Any) -> RestSettings:
    """The adventure's resting settings; the defaults are how ``/rest`` always worked."""
    config = time_config if isinstance(time_config, Mapping) else {}
    stored = config.get(RESTING_KEY)
    raw: Mapping[str, Any] = stored if isinstance(stored, Mapping) else {}
    return RestSettings(
        enabled=raw.get("enabled") is not False,
        command_enabled=raw.get("command_enabled") is not False,
        min_duration=_text(raw.get("min_duration"), DURATION_MAX_LEN),
        max_duration=_text(raw.get("max_duration"), DURATION_MAX_LEN),
        effects=normalize_effects(raw.get("effects")),
    )


def _option(raw: Any) -> Optional[dict[str, str]]:
    if isinstance(raw, str):
        raw = {"duration": raw}
    if not isinstance(raw, Mapping):
        return None
    duration = _text(raw.get("duration"), DURATION_MAX_LEN)
    if not duration:
        return None
    return {"label": _text(raw.get("label"), LABEL_MAX_LEN) or duration, "duration": duration}


def normalize_time_skip(raw: Any) -> dict[str, Any]:
    """The stored shape of an item's ``time_skip`` block."""
    source: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
    entries = source.get("options")
    options = [_option(entry) for entry in (entries if isinstance(entries, list) else [])]
    return {
        "options": [option for option in options if option][:MAX_OPTIONS],
        "free_choice": source.get("free_choice") is True,
        "min_duration": _text(source.get("min_duration"), DURATION_MAX_LEN) or DEFAULT_MIN_DURATION,
        "max_duration": _text(source.get("max_duration"), DURATION_MAX_LEN) or DEFAULT_MAX_DURATION,
        "effects": normalize_effects(source.get("effects")),
    }


def store_time_skip(metadata: dict[str, Any], raw: Any, item_type: Any) -> None:
    """Writes the normalized block into an item's metadata; other item types have none."""
    if is_time_skip_type(item_type):
        metadata[TIME_SKIP_KEY] = normalize_time_skip(raw)
        return
    metadata.pop(TIME_SKIP_KEY, None)


def is_time_skip_type(item_type: Any) -> bool:
    return str(item_type or "").upper() == TIME_SKIP_TYPE


def time_skip_of(item: Any) -> Optional[dict[str, Any]]:
    """The time skip settings of an item (row or dict); ``None`` for other item types."""
    read = item.get if isinstance(item, Mapping) else lambda key: getattr(item, key, None)
    if not is_time_skip_type(read("item_type")):
        return None
    metadata = read("metadata_json")
    return normalize_time_skip(metadata.get(TIME_SKIP_KEY) if isinstance(metadata, Mapping) else {})


def describe_time_skip(item: Any) -> str:
    """The item's offer for the prompts; only its own command moves the clock."""
    config = time_skip_of(item) or normalize_time_skip({})
    offers = [
        option["duration"]
        if option["label"] == option["duration"]
        else f"{option['duration']} ({option['label']})"
        for option in config["options"]
    ]
    if config["free_choice"]:
        offers.append(f"any time from {config['min_duration']} to {config['max_duration']}")
    return f"Skips time: {', '.join(offers)}; only by the player's own choice, never by itself"


@dataclass(frozen=True)
class SkipClock:
    """What a duration is measured with: the session's time system and its time of day."""

    moment: Optional[DayMoment]
    time_system: str
    time_config: Any

    def parse(self, raw: str) -> Optional[int]:
        return parse_skip(raw, self)

    def ticks(self, raw: str) -> Optional[int]:
        """A plain signed duration (the ends of a range), not a time of day."""
        text = raw.strip()
        sign = -1 if text.startswith("-") else 1
        amount = parse_duration(text.lstrip("+-").strip(), self.time_system, self.time_config)
        return None if amount is None else sign * amount


def session_skip_clock(state: Any, adventure: Any) -> SkipClock:
    return SkipClock(
        session_moment(state, adventure),
        session_time_system(state, adventure),
        session_time_config(state, adventure),
    )


def can_use_rest_command(adventure: Any, state: Any) -> bool:
    """Whether the player may let time pass anywhere, with ``/rest`` or the Rest card."""
    settings = rest_settings(session_time_config(state, adventure))
    allowed = settings.enabled and settings.command_enabled
    return allowed and can_rest(adventure, getattr(state, "entity_states", None))


def parse_skip(raw: str, clock: SkipClock) -> Optional[int]:
    """Signed ticks of an item's duration; ``None`` when it names no usable time.

    ``back to 07:00`` is the last time it was 07:00, ``-2h`` two hours ago.
    """
    text = " ".join(str(raw or "").lower().split())
    limit = MAX_SKIP_UNITS * rest_unit_ticks(clock.time_system, clock.time_config)
    if text.startswith("until "):
        return parse_rest(text, clock.moment, clock.time_system, clock.time_config)
    if text.startswith("back to "):
        ahead = parse_rest(
            f"until {text[len('back to ') :]}", clock.moment, clock.time_system, clock.time_config
        )
        day = MAX_REST_UNITS * rest_unit_ticks(clock.time_system, clock.time_config)
        return None if ahead is None else (ahead % day) - day
    ticks = clock.ticks(text)
    return ticks if ticks and abs(ticks) <= limit else None


def skip_range(config: dict[str, Any], clock: SkipClock) -> Optional[tuple[int, int]]:
    """The signed ticks between which the player may choose freely, smallest first."""
    if not config["free_choice"]:
        return None
    ends = [clock.ticks(config["min_duration"]), clock.ticks(config["max_duration"])]
    if ends[0] is None or ends[1] is None:
        return None
    limit = MAX_SKIP_UNITS * rest_unit_ticks(clock.time_system, clock.time_config)
    low, high = sorted(max(-limit, min(limit, end)) for end in (ends[0], ends[1]))
    return (low, high) if low < high else None


def command_range(settings: RestSettings, clock: SkipClock) -> tuple[int, int]:
    """Shortest and longest ``/rest`` in ticks."""
    unit = rest_unit_ticks(clock.time_system, clock.time_config)
    day = MAX_REST_UNITS * unit
    low = clock.ticks(settings.min_duration) or 1
    high = clock.ticks(settings.max_duration) or day
    high = max(1, min(day, high))
    return max(1, min(low, high)), high


def slider_step(low: int, high: int, unit_ticks: int) -> int:
    """The largest round step that hits both ends of the range."""
    for step in (unit_ticks, *(s for s in _STEPS if s < unit_ticks)):
        if low % step == 0 and high % step == 0 and high - low >= step * 4:
            return step
    return 1


def time_skip_view(item: Any, clock: SkipClock) -> Optional[dict[str, Any]]:
    """What the play view needs to offer the item's durations, already counted in ticks."""
    config = time_skip_of(item)
    if config is None:
        return None
    options = [
        {**option, "ticks": ticks}
        for option in config["options"]
        if (ticks := clock.parse(option["duration"])) is not None
    ]
    span = skip_range(config, clock)
    unit = rest_unit_ticks(clock.time_system, clock.time_config)
    free = span and {"min": span[0], "max": span[1], "step": slider_step(*span, unit)}
    return {"options": options, "free": free or None, "unit_ticks": unit}


def mark_time_skips(items: list[dict[str, Any]], state: Any, adventure: Any) -> None:
    """Adds the durations on offer as ``time_skip`` to the TIME_SKIP items of a client payload."""
    if not rest_settings(session_time_config(state, adventure)).enabled:
        return
    clock = session_skip_clock(state, adventure)
    for item in items:
        view = time_skip_view(item, clock)
        if view is not None:
            item["time_skip"] = view


def rest_command_view(state: Any, adventure: Any) -> dict[str, int]:
    """Shortest and longest ``/rest`` for the Rest dialog."""
    clock = session_skip_clock(state, adventure)
    low, high = command_range(rest_settings(clock.time_config), clock)
    unit = rest_unit_ticks(clock.time_system, clock.time_config)
    return {"min": low, "max": high, "unit_ticks": unit}


def chosen_skip(
    config: dict[str, Any], raw: str, clock: SkipClock
) -> tuple[Optional[int], Optional[str]]:
    """(signed ticks, label) of the player's choice; ``(None, None)`` when it is not on offer."""
    wanted = " ".join(raw.lower().split())
    for option in config["options"]:
        if wanted in (option["duration"].lower(), option["label"].lower()):
            return clock.parse(option["duration"]), option["label"]
    span = skip_range(config, clock)
    ticks = clock.parse(wanted) if span else None
    if span is None or ticks is None or not span[0] <= ticks <= span[1]:
        return None, None
    return ticks, None


def switch_clock_on_for_time_skips(manifest: dict[str, Any]) -> None:
    """A generated world with a TIME_SKIP item gets the clock, without which it does nothing."""
    objects = [entry for entry in manifest.get("objects") or [] if isinstance(entry, dict)]
    if any(is_time_skip_type(entry.get("item_type")) for entry in objects):
        manifest["clock_enabled"] = True
