"""Pool NPC checks: something has to spawn them, and nothing may wait for the template itself."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from backend.core.world_validation.context import (
    ValidationContext,
    entity_field,
    entity_id,
    finding,
    metadata,
)
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.pool_npc import POOL_NPC_KEY, is_pool_npc
from backend.engine.rules.spawners import SPAWNERS_KEY, normalize_spawners
from backend.schemas.validation import ValidationFinding

_GOAL_LISTS = ("quests", "sequences", "awards")


def is_pool_entity(npc: dict[str, Any]) -> bool:
    return is_pool_npc({POOL_NPC_KEY: entity_field(npc, POOL_NPC_KEY)})


def _pool_npcs(ctx: ValidationContext) -> dict[str, dict[str, Any]]:
    return {entity_id(npc) or "?": npc for npc in ctx.entities_of("NPC") if is_pool_entity(npc)}


def _script_texts(value: Any) -> Iterator[str]:
    """Every string that calls the script API, wherever the adventure keeps it."""
    if isinstance(value, str):
        if "tw." in value or "game." in value:
            yield value
        return
    children = value.values() if isinstance(value, dict) else value
    for child in children if isinstance(value, (dict, list)) else ():
        yield from _script_texts(child)


def check_unused_pool_npcs(ctx: ValidationContext) -> list[ValidationFinding]:
    """A pool NPC that no scene spawner and no script names never shows up."""
    pool = _pool_npcs(ctx)
    spawned = [
        spawner["npc_id"]
        for scene in ctx.scenes
        for spawner in normalize_spawners(scene.get(SPAWNERS_KEY)) or []
    ]
    sources = "\n".join([*spawned, *_script_texts(ctx.raw)]) if pool else ""
    return [
        finding(
            "warn",
            "pool_npc_never_spawned",
            f"{npc_id} is a pool NPC, but no scene spawner and no script puts a copy of it "
            f"into a scene, so it never appears. Add a spawner to a scene, call "
            f"tw.npcs.spawn('{npc_id}') in a script or make it a regular character.",
            location=f"entity:{npc_id}",
            entity_id=npc_id,
        )
        for npc_id in pool
        if not re.search(rf"\b{re.escape(npc_id)}\b", sources, flags=re.IGNORECASE)
    ]


def _expectations(ctx: ValidationContext, pool: dict[str, Any]) -> Iterator[tuple[str, str]]:
    for name in _GOAL_LISTS:
        for goal in ctx.raw.get(name) or ctx.adventure.get(name) or []:
            goal_id = goal.get("id") or goal.get("key")
            yield str(goal.get("required_defeated_npc_id") or ""), f"{goal_id} needs its defeat"
    for exit_row in ctx.exits:
        route = f"{exit_row.get('from_scene_id')} -> {exit_row.get('to_scene_id')}"
        keeper = (normalize_access(exit_row.get("access")) or {}).get("requires_npc_present")
        yield str(keeper or ""), f"the exit {route} needs it present"
    for npc_id, npc in pool.items():
        companion = npc.get("companion") or metadata(npc).get("companion") or {}
        yield npc_id if companion.get("starts_in_party") else "", "it should start in the party"


def check_expected_pool_npcs(ctx: ValidationContext) -> list[ValidationFinding]:
    """Goals, exits and the party wait for a single character; a pool NPC never is one."""
    pool = {npc_id.upper(): npc for npc_id, npc in _pool_npcs(ctx).items()}
    return [
        finding(
            "warn",
            "pool_npc_expected",
            f"{npc_id} is a pool NPC and never appears itself, but {reason}. Use a regular "
            "character, or a script that looks at its copies (tw.npcs.spawned).",
            location=f"entity:{npc_id}",
            entity_id=npc_id,
        )
        for npc_id, reason in _expectations(ctx, pool)
        if npc_id.upper() in pool
    ]
