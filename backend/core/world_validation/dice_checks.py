"""Dice checks an author placed (``backend.engine.checks.authored``): do they work and hold up?"""

from __future__ import annotations

import json
import re
from typing import Any

from backend.core.world_validation.context import (
    ValidationContext,
    entity_field,
    entity_id,
    finding,
    scene_id,
)
from backend.engine.checks.authored import normalize_checks
from backend.schemas.validation import ValidationFinding

_SETS = re.compile(r"tw\.(?:flags|vars)\.set\(\s*['\"]([^'\"]+)['\"]")
_READS = re.compile(r"tw\.(?:flags|vars)\.(?:get|has)\(\s*['\"]([^'\"]+)['\"]")
# What a chapter needs to end; a finished adventure depends on it.
_CHAPTER_GUARDS = ("guard_expression", "completion_guard_expression")


def _placed(ctx: ValidationContext) -> list[tuple[str, dict[str, Any]]]:
    """(finding location, check) of every authored check."""
    owners = [(f"scene:{scene_id(s)}", s.get("checks")) for s in ctx.scenes]
    owners += [(f"exit:{e.get('id', '?')}", e.get("checks")) for e in ctx.exits]
    owners += [(f"entity:{entity_id(e)}", entity_field(e, "checks")) for e in ctx.entities]
    return [(location, check) for location, raw in owners for check in normalize_checks(raw) or []]


def check_dice_need_rpg(ctx: ValidationContext) -> list[ValidationFinding]:
    placed = _placed(ctx)
    if ctx.is_rpg or not placed:
        return []
    return [
        finding(
            "warn",
            "checks_need_rpg",
            f"The adventure has {len(placed)} dice checks, but they only work in the rule mode "
            "RPG. Switch the mode or remove them.",
            field="rule_enforcement_mode",
        )
    ]


def check_failure_costs(ctx: ValidationContext) -> list[ValidationFinding]:
    """A repeatable check that costs nothing is only rolled until it succeeds."""
    return [
        finding(
            "warn",
            "check_without_consequence",
            f"The check '{check['attempt']}' may be repeated and a failure costs nothing, so the "
            "player just rolls until it works. Give the failure an outcome or a script, or do not "
            "let it be repeated.",
            location=location,
            check_id=check["id"],
        )
        for location, check in _placed(ctx)
        if check["retry"]
        and not check["on_failure_script"]
        and not {"failure", "fumble"} & set(check["outcomes"])
    ]


def _main_path_names(ctx: ValidationContext) -> set[str]:
    """Flags and variables a chapter's end or the victory waits for."""
    guards = [
        sequence.get(key)
        for sequence in ctx.adventure.get("sequences") or []
        if isinstance(sequence, dict)
        for key in _CHAPTER_GUARDS
    ]
    guards.append(ctx.adventure.get("completed_guard_expression"))
    return {name for guard in guards for name in _READS.findall(str(guard or ""))}


def check_main_path_without_dice(ctx: ValidationContext) -> list[ValidationFinding]:
    """The story must not depend on one roll: nothing but this check sets what a chapter needs."""
    needed = _main_path_names(ctx)
    if not needed:
        return []
    placed = _placed(ctx)
    # The stored manifest repeats everything.
    adventure = {k: v for k, v in ctx.adventure.items() if k != "original_manifest"}
    everything = json.dumps(
        [adventure, ctx.scenes, ctx.exits, ctx.entities], default=str, ensure_ascii=False
    ).replace('\\"', "'")
    setters = _SETS.findall(everything)
    return [
        finding(
            "warn",
            "check_blocks_main_path",
            f"Only a success of the check '{check['attempt']}' sets '{name}', which the story "
            "needs to go on. If the roll fails, the player can get stuck. Add a second way.",
            location=location,
            check_id=check["id"],
        )
        for location, check in placed
        if not check["retry"]
        for name in sorted(set(_SETS.findall(check["on_success_script"])) & needed)
        if name not in _SETS.findall(check["on_failure_script"])
        and setters.count(name) <= _SETS.findall(check["on_success_script"]).count(name)
    ]
