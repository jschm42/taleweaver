"""Opening hours of exits: existing NPCs, a running clock, weekdays that can match."""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import ValidationContext, finding
from backend.engine.rules.exit_access import access_of
from backend.engine.time.day_clock import CALENDAR, has_calendar_date
from backend.schemas.validation import ValidationFinding


def _rules(ctx: ValidationContext) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    """(route, exit, access) of every exit with access rules."""
    return [
        (f"{entry.get('from_scene_id')} -> {entry.get('to_scene_id')}", entry, access)
        for entry in ctx.exits
        if (access := access_of(entry))
    ]


def check_access_npc(ctx: ValidationContext) -> list[ValidationFinding]:
    """Errors for exits that wait for an NPC who does not exist (they would never close)."""
    known = {npc_id.upper() for npc_id in ctx.npc_ids}
    return [
        finding(
            "error",
            "exit_access_unknown_npc",
            f"Exit {route} is open while '{npc_id}' is present, but this NPC does not exist.",
            location=f"exit:{entry.get('id', '?')}",
            exit_id=entry.get("id"),
        )
        for route, entry, access in _rules(ctx)
        if (npc_id := access.get("requires_npc_present")) and npc_id.upper() not in known
    ]


def check_access_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """One warning when exits have opening hours but there is no clock with a time of day."""
    routes = ", ".join(route for route, _, access in _rules(ctx) if access.get("open_hours"))
    if not routes:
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
            "exit_hours_without_clock",
            f"Opening hours ({routes}) have no effect: {reason}, or remove the hours.",
            field="clock_enabled",
        )
    ]


def check_access_days(ctx: ValidationContext) -> list[ValidationFinding]:
    """Warns about opening days when the adventure starts on no real date: never open."""
    if has_calendar_date(ctx.adventure.get("time_config")):
        return []
    return [
        finding(
            "warn",
            "exit_days_without_date",
            f"Exit {route} is open on certain weekdays only, but the adventure has no start date, "
            "so it never opens. Set a start date or clear the days.",
            location=f"exit:{entry.get('id', '?')}",
            exit_id=entry.get("id"),
        )
        for route, entry, access in _rules(ctx)
        if access.get("days")
    ]
