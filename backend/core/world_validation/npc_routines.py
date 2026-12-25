"""NPC daily routine checks: existing scenes, a running clock, weekdays that can match."""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import (
    ValidationContext,
    entity_field,
    entity_id,
    finding,
)
from backend.engine.rules.npc_routines import ROUTINE_KEY, normalize_routine
from backend.engine.time.day_clock import CALENDAR, has_calendar_date
from backend.schemas.validation import ValidationFinding


def _routines(ctx: ValidationContext) -> dict[str, list[dict[str, Any]]]:
    routines = {
        entity_id(npc) or "?": normalize_routine(entity_field(npc, ROUTINE_KEY))
        for npc in ctx.entities_of("NPC")
    }
    return {npc_id: windows for npc_id, windows in routines.items() if windows}


def check_routine_scenes(ctx: ValidationContext) -> list[ValidationFinding]:
    """Errors for routine windows in scenes that do not exist (the NPC would not move)."""
    known = {str(scene_id).upper() for scene_id in ctx.scene_ids}
    return [
        finding(
            "error",
            "routine_unknown_scene",
            f"{npc_id}: the daily routine names scene '{window['scene_id']}' "
            f"({window['from']}-{window['to']}), which does not exist.",
            location=f"entity:{npc_id}",
            entity_id=npc_id,
            missing_scene=window["scene_id"],
        )
        for npc_id, windows in _routines(ctx).items()
        for window in windows
        if window["scene_id"].upper() not in known
    ]


def check_routine_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """One warning when the adventure has routines but no clock with a time of day."""
    names = ", ".join(sorted(_routines(ctx)))
    if not names:
        return []
    if ctx.adventure.get("clock_enabled") is not True:
        reason = "the clock is switched off. Switch it on in the time settings"
    elif str(ctx.adventure.get("time_system") or CALENDAR) != CALENDAR:
        reason = "the time system has no time of day. Use the calendar time system"
    else:
        return []
    return [
        finding(
            "warn",
            "routine_without_clock",
            f"Daily routines ({names}) have no effect: {reason}, or remove the routines.",
            field="clock_enabled",
        )
    ]


def check_routine_days(ctx: ValidationContext) -> list[ValidationFinding]:
    """Warns about weekday windows when the adventure starts on no real date."""
    if has_calendar_date(ctx.adventure.get("time_config")):
        return []
    return [
        finding(
            "warn",
            "routine_days_without_date",
            f"{npc_id}: the daily routine has windows for certain weekdays, but the adventure has "
            "no start date, so these windows never apply. Set a start date or clear the days.",
            location=f"entity:{npc_id}",
            entity_id=npc_id,
        )
        for npc_id, windows in _routines(ctx).items()
        if any(window.get("days") for window in windows)
    ]
