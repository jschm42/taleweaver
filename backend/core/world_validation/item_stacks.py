"""Item stack checks: the places exist and can hold items, and nothing counts twice."""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import (
    ValidationContext,
    entity_field,
    entity_id,
    entity_kind,
    finding,
    item_type,
)
from backend.engine.rules.item_resources import has_item_resource
from backend.engine.rules.item_stacks import ITEM_STACK_KEY, can_stack, normalize_item_stack
from backend.schemas.validation import ValidationFinding

_CONTAINERS = {"CONTAINER", "CONTAINER_SWITCH"}


def _stacks(ctx: ValidationContext) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    found = []
    for item in ctx.entities_of("OBJECT"):
        stack = normalize_item_stack(entity_field(item, ITEM_STACK_KEY))
        if stack is not None:
            found.append((entity_id(item) or "?", item, stack))
    return found


def _problem(severity: str, code: str, item: str, text: str) -> ValidationFinding:
    return finding(
        severity, code, f"Item {item}: {text}", location=f"object:{item}", entity_id=item
    )


def check_stack_places(ctx: ValidationContext) -> list[ValidationFinding]:
    """Every place is a scene, a container or an NPC of the adventure."""
    scenes = {scene.upper() for scene in ctx.scene_ids}
    holders = {
        eid.upper()
        for eid, entity in ctx.entities_by_id.items()
        if entity_kind(entity) == "NPC" or item_type(entity) in _CONTAINERS
    }
    findings: list[ValidationFinding] = []
    for item, _entity, stack in _stacks(ctx):
        for place in stack["places"]:
            if place["at"].upper() in scenes | holders:
                continue
            text = f"some of it lies in '{place['at']}', which is no scene, container or NPC."
            findings.append(_problem("error", "stack_unknown_place", item, text))
    return findings


def check_stack_items(ctx: ValidationContext) -> list[ValidationFinding]:
    """Types that cannot stack, and stacks that also carry charges."""
    findings: list[ValidationFinding] = []
    for item, entity, _stack in _stacks(ctx):
        if not can_stack(item_type(entity)):
            text = f"an item of type {item_type(entity)} cannot have a quantity; it is ignored."
            findings.append(_problem("warn", "stack_unsupported_type", item, text))
        elif has_item_resource(entity):
            text = "has both a quantity and charges. All pieces share the same charges."
            findings.append(_problem("warn", "stack_with_resource", item, text))
    return findings
