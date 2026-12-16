"""SOFT UNLOCK RULES block of Pass 1: rule-locked containers and exits of the current region.

Only locks of the current region reach the mechanics model (docs/specs/gm_context.md); the
player may fulfil a rule from any scene of that region. Without a region (runtime dynamic
scenes) the whole session world is listed.
"""

from __future__ import annotations

import json
from typing import Any

from backend.engine.turn.gm_context import in_region, region_scene_ids
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

_HEADER = (
    "\n\nSOFT UNLOCK RULES (CURRENT REGION):\n"
    "- These locks may be unlocked from any scene of this region when the player's action clearly fulfills the rule this turn.\n"
    "- For container unlocks, emit `updated_entities` with the exact `entity_id` and `locked=false`.\n"
    "- For exit unlocks, emit `updated_exits` with exact `from_scene_id`, `to_scene_id`, and `is_locked=false`.\n"
    "- Do not unlock speculatively; only unlock when the action actually satisfies the rule.\n"
)


def is_entity_locked_by_requirements(entity: WorldEntity, overrides: dict[str, Any]) -> bool:
    """The session lock override, else whether the template defines any unlock requirement."""
    state_locked = (
        (overrides.get(entity.id) or {}).get("locked") if isinstance(overrides, dict) else None
    )
    if isinstance(state_locked, bool):
        return state_locked
    metadata = dict(getattr(entity, "metadata_json", None) or {})
    return bool(
        str(metadata.get("code_to_unlock") or "").strip()
        or str(metadata.get("item_to_unlock") or "").strip()
        or str(metadata.get("rule_to_unlock") or "").strip()
    )


def _is_container(entity: WorldEntity) -> bool:
    return (
        str(getattr(entity, "entity_type", "") or "").upper() == "OBJECT"
        and str(getattr(entity, "item_type", "") or "").upper() == "CONTAINER"
    )


def _container_rule(
    entity: WorldEntity, labels: dict[str, str], overrides: dict[str, Any]
) -> dict[str, str] | None:
    if not _is_container(entity) or not is_entity_locked_by_requirements(entity, overrides):
        return None
    rule = str((getattr(entity, "metadata_json", None) or {}).get("rule_to_unlock") or "").strip()
    if not rule:
        return None
    scene_id = str(getattr(entity, "current_scene_id", "") or "")
    return {
        "entity_id": str(entity.id or "").strip(),
        "name": str(entity.name or entity.id or "container").strip(),
        "scene_id": scene_id,
        "scene_label": labels.get(scene_id, scene_id),
        "rule_to_unlock": rule,
    }


def _exit_rule(exit_row: WorldExit, labels: dict[str, str]) -> dict[str, str] | None:
    rule = str(getattr(exit_row, "rule_to_unlock", "") or "").strip()
    if not bool(getattr(exit_row, "is_locked", False)) or not rule:
        return None
    from_id = str(getattr(exit_row, "from_scene_id", "") or "")
    to_id = str(getattr(exit_row, "to_scene_id", "") or "")
    return {
        "from_scene_id": from_id,
        "from_scene_label": labels.get(from_id, from_id),
        "to_scene_id": to_id,
        "to_scene_label": labels.get(to_id, to_id),
        "label": str(getattr(exit_row, "label", "") or "").strip(),
        "rule_to_unlock": rule,
    }


def build_unlock_rules_prompt_block(
    all_entities: list[WorldEntity],
    all_exits: list[WorldExit],
    all_scenes: list[WorldScene],
    overrides: dict[str, Any],
    current_scene_id: Any,
) -> str:
    """The block, or ``""`` when the region has no rule-locked container or exit."""
    labels = {str(scene.id): str(scene.label or scene.id) for scene in all_scenes}
    region = region_scene_ids(all_scenes, current_scene_id)
    containers = [
        rule
        for ent in all_entities
        if in_region(getattr(ent, "current_scene_id", None), region)
        and (rule := _container_rule(ent, labels, overrides))
    ]
    exits = [
        rule
        for ex in all_exits
        if (in_region(ex.from_scene_id, region) or in_region(ex.to_scene_id, region))
        and (rule := _exit_rule(ex, labels))
    ]
    if not containers and not exits:
        return ""
    payload = {"containers": containers, "exits": exits}
    return _HEADER + (
        f"RULE_LOCKS_JSON: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}"
    )
