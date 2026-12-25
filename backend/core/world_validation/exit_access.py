"""Opening hours checks: the NPC exists, the clock runs, weekdays can match."""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import ValidationContext, entity_id, finding
from backend.engine.rules.exit_access import normalize_access
from backend.engine.time.day_clock import CALENDAR, has_calendar_date
from backend.schemas.validation import ValidationFinding


def _ruled_exits(ctx: ValidationContext) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    """(route, exit, access rule) of every exit with an access rule."""
    return [
        (f"{ex.get('from_scene_id')} -> {ex.get('to_scene_id')}", ex, access)
        for ex in ctx.exits
        if (access := normalize_access(ex.get("access")))
    ]


def check_access_npcs(ctx: ValidationContext) -> list[ValidationFinding]:
    """An exit that waits for an NPC that does not exist would never open."""
    known = {str(entity_id(npc) or "").upper() for npc in ctx.entities_of("NPC")}
    return [
        finding(
            "error",
            "exit_access_unknown_npc",
            f"Exit {route} opens only while NPC '{access['requires_npc_present']}' is there, "
            "but this character does not exist.",
            location=f"exit:{ex.get('id', '?')}",
            exit_id=ex.get("id"),
        )
        for route, ex, access in _ruled_exits(ctx)
        if access.get("requires_npc_present") and access["requires_npc_present"] not in known
    ]


def check_access_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """Hours need the clock with a time of day, weekdays a start date."""
    timed = [(route, access) for route, _, access in _ruled_exits(ctx) if access.get("open_hours")]
    if not timed:
        return []
    routes = ", ".join(route for route, _ in timed)
    if ctx.adventure.get("clock_enabled") is not True:
        reason = "the clock is switched off. Switch it on in the time settings"
    elif str(ctx.adventure.get("time_system") or CALENDAR) != CALENDAR:
        reason = "the time system has no time of day. Use the calendar time system"
    elif has_calendar_date(ctx.adventure.get("time_config")):
        return []
    else:
        dated = ", ".join(route for route, access in timed if access.get("days"))
        return _days_without_date(dated)
    return [
        finding(
            "warn",
            "exit_hours_without_clock",
            f"Opening hours ({routes}) have no effect: {reason}, or remove the hours.",
            field="clock_enabled",
        )
    ]


def _days_without_date(routes: str) -> list[ValidationFinding]:
    if not routes:
        return []
    return [
        finding(
            "warn",
            "exit_days_without_date",
            f"Opening days ({routes}) have no effect: the adventure has no start date, so the "
            "hours apply every day. Set a start date or clear the days.",
            field="time_config",
        )
    ]
