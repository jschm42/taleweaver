"""Scene spawner checks: the NPC exists, conditions compile, times can be read and judged."""

from __future__ import annotations

import ast
from typing import Any, Optional

from backend.core.world_validation.context import ValidationContext, entity_id, finding, scene_id
from backend.core.world_validation.pool_npcs import is_pool_entity
from backend.engine.rules.spawners import SPAWNERS_KEY, normalize_spawners
from backend.engine.time.adapter import parse_to_ticks
from backend.engine.time.day_clock import has_calendar_date, has_time_of_day
from backend.schemas.validation import ValidationFinding


def _spawners(ctx: ValidationContext) -> list[tuple[str, dict[str, Any]]]:
    return [
        (scene_id(scene) or "?", spawner)
        for scene in ctx.scenes
        for spawner in normalize_spawners(scene.get(SPAWNERS_KEY)) or []
    ]


def _problem(
    severity: str, code: str, place: str, spawner: dict[str, Any], text: str
) -> ValidationFinding:
    message = f"Scene {place}: the spawner of '{spawner['npc_id']}' {text}"
    return finding(severity, code, message, location=f"scene:{place}", scene_id=place)


def check_spawner_npcs(ctx: ValidationContext) -> list[ValidationFinding]:
    """A spawner needs its NPC, which should be a pool NPC (else it also stands there itself)."""
    npcs = {str(entity_id(npc) or "").upper(): npc for npc in ctx.entities_of("NPC")}
    findings: list[ValidationFinding] = []
    for place, spawner in _spawners(ctx):
        npc = npcs.get(spawner["npc_id"])
        if npc is None:
            text = "names a character that does not exist."
            findings.append(_problem("error", "spawner_unknown_npc", place, spawner, text))
        elif not is_pool_entity(npc):
            text = (
                "uses a regular character, who also appears itself. Mark it as a pool NPC "
                "if only the copies should appear."
            )
            findings.append(_problem("warn", "spawner_regular_npc", place, spawner, text))
    return findings


def _syntax_error(expression: str) -> Optional[str]:
    try:
        ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        return exc.msg
    return None


def check_spawner_rules(ctx: ValidationContext) -> list[ValidationFinding]:
    """Guards that never hold because they do not compile, and waiting times nobody can read."""
    system = str(ctx.adventure.get("time_system") or "calendar")
    config = ctx.adventure.get("time_config")
    findings: list[ValidationFinding] = []
    for place, spawner in _spawners(ctx):
        if error := _syntax_error(spawner.get("guard_expression") or "True"):
            text = f"has a condition that is no valid Python expression ({error})."
            findings.append(_problem("error", "spawner_invalid_guard", place, spawner, text))
        wait = spawner.get("respawn_after")
        if (
            wait
            and parse_to_ticks(wait, system, config if isinstance(config, dict) else {}) is None
        ):
            text = f"has an unreadable respawn time '{wait}'. Use e.g. '8h' or '1d'."
            findings.append(_problem("error", "spawner_invalid_respawn", place, spawner, text))
    return findings


def check_spawner_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """Hours need the clock with a time of day, weekdays a start date."""
    timed = [(place, s) for place, s in _spawners(ctx) if s.get("open_hours")]
    places = ", ".join(sorted({place for place, _ in timed}))
    dated = ", ".join(sorted({place for place, s in timed if s.get("days")}))
    clock_on = ctx.adventure.get("clock_enabled") is True
    if timed and not (clock_on and has_time_of_day(ctx.adventure.get("time_system"))):
        text = (
            f"The spawner hours ({places}) have no effect: they need the clock with a time of day. "
            "Use the day and time clock, or a condition such as tw.time.elapsed in place of hours."
        )
        return [finding("warn", "spawner_hours_without_clock", text, field="clock_enabled")]
    if dated and not has_calendar_date(ctx.adventure.get("time_config")):
        text = (
            f"The spawner weekdays ({dated}) have no effect: the adventure has no start date, so "
            "every day counts. Set one in the time settings."
        )
        return [finding("warn", "spawner_days_without_date", text, field="time_config")]
    return []
