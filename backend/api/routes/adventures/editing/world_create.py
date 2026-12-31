"""Creates template scenes and exits; the caller commits."""

from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.editing.common import (
    _ensure_template_scene_exists,
    _normalize_lock_fields,
    _sanitize_object_id,
)
from backend.api.routes.adventures.editing.entity_update.fields import (
    EXIT_SCRIPT_FIELDS,
    copy_scripts,
)
from backend.api.routes.adventures.editing.schemas import ExitCreateRequest, SceneCreateRequest
from backend.api.routes.adventures.editing.section_crud import resolve_target_section
from backend.engine.checks.authored import normalize_checks
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.travel_time import normalize_travel_label, normalize_travel_minutes
from backend.engine.world.dynamic_scene_schemas import (
    build_dynamic_placeholder_scene_id,
    normalize_dynamic_zone,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene


def _clean_decorative_objects(decorative_objects: list[str] | None) -> list[str]:
    """Validate, trim, and cap decorative objects to at most 7 items."""
    if not decorative_objects:
        return []
    cleaned: list[str] = []
    for item in decorative_objects:
        text = item.strip()
        if not text:
            continue
        if len(text) > 100:
            raise HTTPException(
                status_code=400, detail="Each decorative object must be at most 100 characters."
            )
        cleaned.append(text)
    return cleaned[:7]


async def create_template_scene(
    db: AsyncSession, adv: AdventureTemplate, payload: SceneCreateRequest
) -> WorldScene:
    """Validates and adds a scene (HTTP 4xx on bad input or a used id). Does not commit."""
    template_id = adv.id
    scene_id = _sanitize_object_id(payload.scene_id, "scene_id")
    if scene_id.upper().startswith("DYN_"):
        raise HTTPException(
            status_code=400,
            detail="Scene IDs starting with 'DYN_' are reserved for dynamic scene placeholders.",
        )
    norm_zone = (
        normalize_dynamic_zone(payload.dynamic_zone)
        if isinstance(payload.dynamic_zone, dict)
        else None
    )
    label = str(payload.label or "").strip()
    description = str(payload.description or "").strip() or (
        norm_zone["theme"] if norm_zone else ""
    )
    if not label:
        raise HTTPException(status_code=400, detail="label is required")
    if not description:
        raise HTTPException(status_code=400, detail="description is required")

    clean_decor = _clean_decorative_objects(payload.decorative_objects)
    section_id = resolve_target_section(adv, payload.section_id)

    existing_scene = await db.execute(
        select(WorldScene).where(
            WorldScene.template_id == template_id,
            WorldScene.session_id.is_(None),
            WorldScene.id == scene_id,
        )
    )
    if existing_scene.scalars().first():
        raise HTTPException(status_code=409, detail="scene_id already exists")

    existing_entity = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
            WorldEntity.id == scene_id,
        )
    )
    if existing_entity.scalars().first():
        raise HTTPException(status_code=409, detail="ID already exists as an entity")

    scene = WorldScene(
        id=scene_id,
        template_id=template_id,
        session_id=None,
        label=label,
        description=description,
        image_url=str(payload.image_url or "").strip() or None,
        decorative_objects=clean_decor or None,
        dynamic_zone=norm_zone,
        section_id=section_id,
    )
    db.add(scene)
    await db.flush()
    return scene


def _mirror_exit(adv: AdventureTemplate, world_exit: WorldExit) -> None:
    """Adds the exit to the adventure's original manifest."""
    if not isinstance(adv.original_manifest, dict) or not isinstance(
        adv.original_manifest.get("exits"), list
    ):
        return
    manifest = deepcopy(adv.original_manifest)
    manifest["exits"].append(
        {
            "id": world_exit.id,
            "from_scene_id": world_exit.from_scene_id,
            "to_scene_id": world_exit.to_scene_id,
            "label": world_exit.label,
            "exit_type": world_exit.exit_type,
            "is_bidirectional": (world_exit.exit_type == "bidirectional"),
            "is_locked": world_exit.is_locked,
            "is_revealed": world_exit.is_revealed,
            "companions_allowed": world_exit.companions_allowed is not False,
            "travel_minutes": world_exit.travel_minutes,
            "travel_label": world_exit.travel_label,
            "access": world_exit.access,
            "checks": world_exit.checks,
            "lock_description": world_exit.lock_description,
            "code_to_unlock": world_exit.code_to_unlock,
            "item_to_unlock": world_exit.item_to_unlock,
            "rule_to_unlock": world_exit.rule_to_unlock,
            "dynamic_zone": world_exit.dynamic_zone,
            **{f: getattr(world_exit, f) for f in EXIT_SCRIPT_FIELDS},
        }
    )
    adv.original_manifest = manifest
    flag_modified(adv, "original_manifest")


async def create_template_exit(
    db: AsyncSession, adv: AdventureTemplate, payload: ExitCreateRequest
) -> WorldExit:
    """Validates and adds an exit (HTTP 4xx on bad input). Does not commit."""
    template_id = adv.id
    from_scene_id = _sanitize_object_id(payload.from_scene_id, "from_scene_id")
    await _ensure_template_scene_exists(db, template_id, from_scene_id)

    dynamic_zone = normalize_dynamic_zone(payload.dynamic_zone)
    raw_to = str(payload.to_scene_id or "").strip()
    if dynamic_zone:
        to_scene_id = build_dynamic_placeholder_scene_id(
            dynamic_zone["zone_id"], dynamic_zone.get("depth", 1)
        )
    else:
        to_scene_id = _sanitize_object_id(raw_to, "to_scene_id")
        if from_scene_id == to_scene_id:
            raise HTTPException(status_code=400, detail="from_scene_id and to_scene_id must differ")
        await _ensure_template_scene_exists(db, template_id, to_scene_id)

    # The label names the passage itself ("an old rusty gate"), the same from both sides.
    label = str(payload.label or "").strip()
    if not label:
        raise HTTPException(status_code=400, detail="label is required")
    if len(label) > 100:
        raise HTTPException(status_code=400, detail="label must be at most 100 characters")

    code, item, rule = _normalize_lock_fields(
        code_to_unlock=payload.code_to_unlock,
        item_to_unlock=payload.item_to_unlock,
        rule_to_unlock=payload.rule_to_unlock,
    )

    lock_description = str(payload.lock_description or "").strip()
    if (code or item or rule) and not lock_description:
        raise HTTPException(
            status_code=400,
            detail="A lock description is required when a code, item, or rule gate is configured on an exit.",
        )

    world_exit = WorldExit(
        template_id=template_id,
        session_id=None,
        from_scene_id=from_scene_id,
        to_scene_id=to_scene_id,
        label=label,
        exit_type=payload.exit_type,
        is_locked=bool(
            payload.is_locked
            or code
            or item
            or rule
            or str(payload.unlock_expression or "").strip()
        ),
        is_revealed=bool(payload.is_revealed),
        companions_allowed=payload.companions_allowed is not False,
        travel_minutes=normalize_travel_minutes(payload.travel_minutes),
        travel_label=normalize_travel_label(payload.travel_label),
        access=normalize_access(payload.access),
        checks=normalize_checks(payload.checks),
        lock_description=lock_description or None,
        code_to_unlock=code or None,
        item_to_unlock=item or None,
        rule_to_unlock=rule or None,
        dynamic_zone=dynamic_zone,
    )
    copy_scripts(world_exit, payload, EXIT_SCRIPT_FIELDS)
    db.add(world_exit)
    await db.flush()  # assigns the generated id before it is mirrored into the manifest
    _mirror_exit(adv, world_exit)
    return world_exit
