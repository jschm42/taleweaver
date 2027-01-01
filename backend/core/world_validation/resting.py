"""Resting checks: TIME_SKIP items can work, durations are readable, status effects exist."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Optional

from backend.core.world_validation.context import ValidationContext, entity_id, finding
from backend.engine.rules.resting import SkipClock, rest_settings, time_skip_of
from backend.engine.rules.status_effects import normalize_effect_id
from backend.engine.time.day_clock import DayMoment, has_time_of_day
from backend.schemas.validation import ValidationFinding

_Skips = list[tuple[str, dict[str, Any]]]


def _time_skips(ctx: ValidationContext) -> _Skips:
    """(item id, settings) of every TIME_SKIP item."""
    return [
        (str(entity_id(item) or "?"), config)
        for item in ctx.entities_of("OBJECT")
        if (config := _config_of(item)) is not None
    ]


def _config_of(item: Any) -> Optional[dict[str, Any]]:
    """Exported manifests hold the block next to the item, rows in the metadata."""
    if isinstance(item, dict) and isinstance(item.get("time_skip"), dict):
        item = {**item, "metadata_json": {"time_skip": item["time_skip"]}}
    return time_skip_of(item)


def _clock(ctx: ValidationContext) -> SkipClock:
    """Noon of some day: only whether a duration can be read matters here."""
    system = str(ctx.adventure.get("time_system") or "calendar")
    moment = DayMoment(day=1, minute=720) if has_time_of_day(system) else None
    return SkipClock(moment, system, ctx.adventure.get("time_config") or {})


def _item_finding(severity: str, code: str, item: str, text: str) -> ValidationFinding:
    return finding(
        severity, code, f"Item '{item}' {text}", location=f"object:{item}", entity_id=item
    )


def check_time_skip_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """Without a clock, or with resting switched off, the items do nothing."""
    items = ", ".join(item for item, _ in _time_skips(ctx))
    if not items:
        return []
    if ctx.adventure.get("clock_enabled") is not True:
        reason, field = (
            "the clock is switched off. Switch it on in the time settings",
            "clock_enabled",
        )
    elif not rest_settings(ctx.adventure.get("time_config")).enabled:
        reason, field = "resting is switched off. Switch it on on the Resting page", "time_config"
    else:
        return []
    text = f"Time skip items ({items}) have no effect: {reason}."
    return [finding("warn", "time_skip_without_clock", text, field=field)]


def check_time_skip_options(ctx: ValidationContext) -> list[ValidationFinding]:
    """Every item offers something, and every duration can be read."""
    clock, findings = _clock(ctx), []
    for item, config in _time_skips(ctx):
        if not config["options"] and not config["free_choice"]:
            text = "offers no time: add an option or allow a free choice."
            findings.append(_item_finding("error", "time_skip_empty", item, text))
        findings.extend(
            _item_finding(
                "error",
                "time_skip_bad_duration",
                item,
                f"has the duration '{option['duration']}', which cannot be read in this "
                "adventure's time system (examples: 6h, until 07:00, -2h, back to 20:00).",
            )
            for option in config["options"]
            if clock.parse(option["duration"]) is None
        )
        findings.extend(_range_findings(clock, item, config))
    return findings


def _range_findings(
    clock: SkipClock, item: str, config: dict[str, Any]
) -> Iterator[ValidationFinding]:
    if not config["free_choice"]:
        return
    low, high = clock.ticks(config["min_duration"]), clock.ticks(config["max_duration"])
    if low is None or high is None or low >= high:
        span = f"{config['min_duration']} to {config['max_duration']}"
        text = f"has an unusable free range ({span}): name a shorter and a longer duration."
        yield _item_finding("error", "time_skip_bad_range", item, text)


def check_rest_status_effects(ctx: ValidationContext) -> list[ValidationFinding]:
    """Status effects a rest sets or cures must be in the adventure's catalog."""
    catalog = ctx.adventure.get("status_effects")
    known = {
        normalize_effect_id(entry.get("id"))
        for entry in (catalog if isinstance(catalog, list) else [])
        if isinstance(entry, dict)
    }
    blocks = [("The resting settings", rest_settings(ctx.adventure.get("time_config")).effects)]
    blocks += [(f"Item '{item}'", config["effects"]) for item, config in _time_skips(ctx)]
    return [
        finding(
            "error",
            "rest_unknown_status_effect",
            f"{owner} names the unknown status effect '{effect}'.",
            field="time_config",
        )
        for owner, effects in blocks
        for key in ("apply_status_effects", "cure_status_effects")
        for effect in (effects or {}).get(key, [])
        if effect not in known
    ]
