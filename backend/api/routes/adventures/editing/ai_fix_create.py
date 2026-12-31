"""Assistant patches that create elements (``new_scene``, ``new_exit``, ``new_npc``, ...).

Only the editor assistant may create; AI fix suggestions stay update-only. A create patch carries
the new id in ``target_id`` (an exit its route ``FROM->TO``) and the starting fields in
``field_updates``. Anything beyond these fields is configured by a regular patch that follows it in
the same proposal. What may be created is decided in ``ai_fix_create_rules``.
"""

from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.ai_fix_create_rules import (
    CREATE_TARGET_TYPES,
    ROUTE_SEPARATOR,
    KnownWorld,
    route_ends,
    upper_id,
)
from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.schemas import (
    EntityCreateRequest,
    ExitCreateRequest,
    QuestCreateRequest,
    SceneCreateRequest,
)
from backend.api.routes.adventures.editing.story_crud import create_template_quest
from backend.api.routes.adventures.editing.world_create import (
    create_template_exit,
    create_template_scene,
)
from backend.models.adventure_template import AdventureTemplate
from backend.schemas.validation import FixProposalEntityPatch

_ID_FIELDS = frozenset(
    {
        "current_scene_id",
        "section_id",
        "item_type",
        "item_to_unlock",
        "required_item_id",
        "required_scene_id",
        "required_defeated_npc_id",
    }
)
_ROUTE_FIELDS = ("from_scene_id", "to_scene_id")


def _region_beside(scene_id: str, proposed: list[dict[str, Any]], world: KnownWorld) -> Any:
    """The region of an existing scene the new scene is joined to in the same proposal."""
    routes = [route_ends(p["target_id"]) for p in proposed if p["target_type"] == "new_exit"]
    partners = [end for ends in routes if scene_id in ends for end in ends if end != scene_id]
    joined = [*partners, *(end for ends in routes for end in ends)]
    return next((world.scene_regions[s] for s in joined if world.scene_regions.get(s)), None)


def _normalized(raw: dict[str, Any]) -> dict[str, Any]:
    """A create patch with upper-case ids; an exit gets its route as id."""
    updates = {
        key: upper_id(value) if key in _ID_FIELDS and value else value
        for key, value in raw["field_updates"].items()
    }
    target_id = upper_id(raw.get("target_id"))
    if raw["target_type"] == "new_exit":
        ends = [upper_id(updates.pop(name, None)) for name in _ROUTE_FIELDS]
        parts = ends if all(ends) else list(route_ends(target_id))
        target_id = ROUTE_SEPARATOR.join(parts) if all(parts) else target_id
        updates["exit_type"] = str(updates.get("exit_type") or "bidirectional").strip().lower()
    return {**raw, "target_id": target_id, "field_updates": updates}


def normalize_creations(
    raw_patches: list[dict[str, Any]], world: KnownWorld
) -> list[dict[str, Any]]:
    """The patches with normalized creations; a new scene without a region gets its neighbour's."""
    patches = [
        _normalized(p)
        if p.get("target_type") in CREATE_TARGET_TYPES and isinstance(p.get("field_updates"), dict)
        else p
        for p in raw_patches
    ]
    for patch in patches:
        updates = patch.get("field_updates")
        if patch.get("target_type") != "new_scene" or not isinstance(updates, dict):
            continue
        region = updates.get("section_id") or _region_beside(patch["target_id"], patches, world)
        if region:
            updates["section_id"] = region
    return patches


def _entity_request(patch: FixProposalEntityPatch) -> EntityCreateRequest:
    updates = patch.field_updates
    is_object = patch.target_type == "new_object"
    return EntityCreateRequest(
        entity_id=upper_id(patch.target_id),
        entity_type="OBJECT" if is_object else "NPC",
        scene_id=upper_id(updates.get("current_scene_id")),
        name=str(updates.get("name") or "").strip(),
        description=str(updates.get("description") or "").strip(),
        appearance=str(updates.get("appearance") or "").strip()[:300] or None,
        item_type=str(updates.get("item_type") or "DEFAULT").upper() if is_object else None,
        is_portable=updates.get("is_portable") if is_object else None,
        goal=updates.get("goal"),
        character=updates.get("character"),
        is_killable=updates.get("is_killable"),
        hp=updates.get("hp"),
        is_hidden=updates.get("is_hidden"),
        reveal_rule=updates.get("reveal_rule") if is_object else None,
    )


async def _create(db: AsyncSession, adv: AdventureTemplate, patch: FixProposalEntityPatch) -> str:
    """Creates the element and returns its id."""
    updates: dict[str, Any] = {k: v for k, v in patch.field_updates.items() if v is not None}
    if patch.target_type == "new_scene":
        scene = SceneCreateRequest(**{**updates, "scene_id": upper_id(patch.target_id)})
        return str((await create_template_scene(db, adv, scene)).id)
    if patch.target_type == "new_exit":
        start, end = route_ends(str(patch.target_id or ""))
        ends = {"from_scene_id": start, "to_scene_id": end}
        row = await create_template_exit(db, adv, ExitCreateRequest(**{**updates, **ends}))
        return str(row.id)
    if patch.target_type == "new_quest":
        quest = QuestCreateRequest(**{**updates, "id": upper_id(patch.target_id)})
        return str(create_template_quest(adv, quest)["id"])
    return str((await create_template_entity(db, adv.id, _entity_request(patch))).id)


async def apply_create_patch(
    db: AsyncSession, adv: AdventureTemplate, patch: FixProposalEntityPatch
) -> str:
    """Creates the element of a create patch; returns its 'type:id' tag (HTTP 4xx on bad input)."""
    try:
        created_id = await _create(db, adv, patch)
    except ValidationError as error:
        raise HTTPException(
            status_code=400, detail=f"{patch.target_type}: {error.errors()[0]['msg']}"
        ) from error
    await db.flush()
    return f"{patch.target_type}:{created_id}"
