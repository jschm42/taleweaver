"""Updates for scenes (incl. ID rename cascade) and exits (incl. lock gates)."""

from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.editing.common import _normalize_lock_fields
from backend.api.routes.adventures.editing.entity_update.fields import (
    EXIT_SCRIPT_FIELDS,
    copy_scripts,
    given,
    template_row_exists,
    template_rows,
    validated_new_id,
)
from backend.api.routes.adventures.editing.entity_update.held_stacks import update_held_stacks
from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest
from backend.api.routes.adventures.editing.section_crud import resolve_target_section
from backend.engine.audio.audio_library import track_id_or_none
from backend.engine.checks.authored import normalize_checks
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.fast_travel import normalize_unlock_mode
from backend.engine.rules.item_stack_places import rename_stack_place
from backend.engine.rules.spawners import normalize_spawners
from backend.engine.rules.travel_time import normalize_travel_label, normalize_travel_minutes
from backend.engine.world.dynamic_scene_schemas import (
    build_dynamic_placeholder_scene_id,
    normalize_dynamic_zone,
)
from backend.engine.world.scene_fields import (
    SCENE_AUDIO_FIELDS,
    SCENE_CHECK_FIELDS,
    SCENE_RESPAWN_FIELDS,
    SCENE_SCRIPT_FIELDS,
    SCENE_SECTION_FIELDS,
    SCENE_SPAWNER_FIELDS,
    SCENE_TRAVEL_FIELDS,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

# Exit columns mirrored into the manifest's exit entries.
_EXIT_MANIFEST_FIELDS = (
    "to_scene_id",
    "label",
    "exit_type",
    "is_locked",
    "is_revealed",
    "companions_allowed",
    "travel_minutes",
    "travel_label",
    "access",
    "checks",
    "lock_description",
    "code_to_unlock",
    "item_to_unlock",
    "rule_to_unlock",
    "dynamic_zone",
    *EXIT_SCRIPT_FIELDS,
)
_LOCK_FIELDS = ("code_to_unlock", "item_to_unlock", "rule_to_unlock")
_MAX_SCENE_ID_LENGTH = 50
_MAX_DECORATIVE_OBJECTS = 7
_MAX_DECORATIVE_OBJECT_LENGTH = 100


async def _rename_scene(
    db: AsyncSession, template_id: str, adv: AdventureTemplate, scene: WorldScene, raw_id: str
) -> None:
    """Change a scene ID and repoint exits, entities, and the manifest scene entry."""
    old_id = scene.id
    new_id = validated_new_id(raw_id, "Scene", _MAX_SCENE_ID_LENGTH)
    if new_id == old_id:
        return
    if await template_row_exists(db, WorldScene, template_id, new_id):
        raise HTTPException(status_code=409, detail=f"Scene ID '{new_id}' already exists")
    if await template_row_exists(db, WorldEntity, template_id, new_id):
        raise HTTPException(status_code=409, detail=f"ID '{new_id}' is already taken by an entity")

    scene.id = new_id
    for world_exit in await template_rows(db, WorldExit, template_id):
        if world_exit.from_scene_id == old_id:
            world_exit.from_scene_id = new_id
        if world_exit.to_scene_id == old_id:
            world_exit.to_scene_id = new_id
    for ent in await template_rows(db, WorldEntity, template_id):
        if ent.current_scene_id == old_id:
            ent.current_scene_id = new_id
        rename_stack_place(ent, old_id, new_id)

    _rename_manifest_scene(adv, old_id, new_id)


def _rename_manifest_scene(adv: AdventureTemplate, old_id: str, new_id: str) -> None:
    manifest = deepcopy(adv.original_manifest or {})
    if manifest.get("start_scene_id") == old_id:
        manifest["start_scene_id"] = new_id
    for item in manifest.get("scenes") or []:
        if isinstance(item, dict) and item.get("id") == old_id:
            item["id"] = new_id
    adv.original_manifest = manifest
    flag_modified(adv, "original_manifest")


def _decorative_objects(values: list[str]) -> list[str] | None:
    decor: list[str] = []
    for value in values:
        stripped = value.strip()
        if len(stripped) > _MAX_DECORATIVE_OBJECT_LENGTH:
            raise HTTPException(
                status_code=400,
                detail="Each decorative object must be at most 100 characters.",
            )
        if stripped:
            decor.append(stripped)
    return decor[:_MAX_DECORATIVE_OBJECTS] or None


def _sync_scene_manifest(adv: AdventureTemplate, scene: WorldScene) -> None:
    """Mirrors the scene scripts into the manifest, adding the scene if the editor created it.

    Sessions read init_script and scene helpers from their manifest snapshot, so a scene
    missing from the manifest would lose its helpers in every new game.
    """
    if not isinstance(adv.original_manifest, dict):
        return
    manifest = deepcopy(adv.original_manifest)
    scenes = manifest.get("scenes") if isinstance(manifest.get("scenes"), list) else []
    entry = next((s for s in scenes if isinstance(s, dict) and s.get("id") == scene.id), None)
    if entry is None:
        entry = {"id": scene.id, "name": scene.label, "description": scene.description}
        scenes.append(entry)
    fields = (
        *SCENE_SCRIPT_FIELDS,
        *SCENE_AUDIO_FIELDS,
        *SCENE_RESPAWN_FIELDS,
        *SCENE_SECTION_FIELDS,
        *SCENE_TRAVEL_FIELDS,
        *SCENE_CHECK_FIELDS,
        *SCENE_SPAWNER_FIELDS,
    )
    entry.update({f: getattr(scene, f) for f in fields})
    entry["dynamic_zone"] = scene.dynamic_zone
    manifest["scenes"] = scenes
    adv.original_manifest = manifest
    flag_modified(adv, "original_manifest")


def _update_scene_dynamic_zone(scene: WorldScene, payload: EntityUpdateRequest) -> None:
    if "dynamic_zone" not in payload.model_fields_set:
        return
    scene.dynamic_zone = (
        normalize_dynamic_zone(payload.dynamic_zone)
        if isinstance(payload.dynamic_zone, dict)
        else None
    )
    flag_modified(scene, "dynamic_zone")


async def update_scene(
    db: AsyncSession, template_id: str, adv: AdventureTemplate, payload: EntityUpdateRequest
) -> None:
    rows = await template_rows(db, WorldScene, template_id, WorldScene.id == payload.target_id)
    if not rows:
        return
    scene = rows[0]
    if given(payload, "new_id"):
        await _rename_scene(db, template_id, adv, scene, payload.new_id or "")
    if given(payload, "name"):
        scene.label = payload.name
    if given(payload, "description"):
        scene.description = (payload.description or "").strip()
    if given(payload, "decorative_objects"):
        scene.decorative_objects = _decorative_objects(payload.decorative_objects or [])
        flag_modified(scene, "decorative_objects")
    if given(payload, "audio_track_id"):
        scene.audio_track_id = track_id_or_none(payload.audio_track_id)
    _update_scene_dynamic_zone(scene, payload)
    _update_scene_places(scene, adv, payload)
    if payload.held_stacks is not None:
        await update_held_stacks(db, template_id, scene, payload.held_stacks)
    copy_scripts(scene, payload, SCENE_SCRIPT_FIELDS)
    _sync_scene_manifest(adv, scene)


def _update_scene_places(
    scene: WorldScene, adv: AdventureTemplate, payload: EntityUpdateRequest
) -> None:
    """Revival point, region, fast travel point, dice checks and spawners of a scene."""
    if given(payload, "is_respawn_point"):
        scene.is_respawn_point = payload.is_respawn_point is True
    # Every scene keeps a region: an empty value leaves the current one.
    if given(payload, "section_id") and (payload.section_id or "").strip():
        scene.section_id = resolve_target_section(adv, payload.section_id)
    if given(payload, "is_fast_travel_point"):
        scene.is_fast_travel_point = payload.is_fast_travel_point is True
    if given(payload, "fast_travel_unlock"):
        scene.fast_travel_unlock = normalize_unlock_mode(payload.fast_travel_unlock)
    if given(payload, "checks"):
        scene.checks = normalize_checks(payload.checks)
    if given(payload, "spawners"):
        scene.spawners = normalize_spawners(payload.spawners)


def _update_exit_lock(world_exit: WorldExit, payload: EntityUpdateRequest) -> None:
    """Only one of code/item/rule gates an exit (code > item > rule)."""
    current = {f: getattr(world_exit, f) or "" for f in _LOCK_FIELDS}
    sent = {f: str(getattr(payload, f) or "") for f in _LOCK_FIELDS if given(payload, f)}
    code, item, rule = _normalize_lock_fields(**{**current, **sent})
    if (code or item or rule) and not str(world_exit.lock_description or "").strip():
        raise HTTPException(
            status_code=400,
            detail="A lock description is required when a code, item, or rule gate is configured on an exit.",
        )
    world_exit.code_to_unlock = code
    world_exit.item_to_unlock = item
    world_exit.rule_to_unlock = rule


def _sync_exit_manifest(
    adv: AdventureTemplate, world_exit: WorldExit, previous_to_scene_id: str | None = None
) -> None:
    manifest = adv.original_manifest
    if not isinstance(manifest, dict) or not isinstance(manifest.get("exits"), list):
        return
    manifest = deepcopy(manifest)
    routes = {(world_exit.from_scene_id, world_exit.to_scene_id)}
    if previous_to_scene_id:
        routes.add((world_exit.from_scene_id, previous_to_scene_id))
    for item in manifest["exits"]:
        if not isinstance(item, dict):
            continue
        if (
            item.get("id") != world_exit.id
            and (item.get("from_scene_id"), item.get("to_scene_id")) not in routes
        ):
            continue
        item.update({f: getattr(world_exit, f) for f in _EXIT_MANIFEST_FIELDS})
        item["is_bidirectional"] = world_exit.exit_type == "bidirectional"
    adv.original_manifest = manifest
    flag_modified(adv, "original_manifest")


def _update_exit_dynamic_zone(world_exit: WorldExit, payload: EntityUpdateRequest) -> None:
    if "dynamic_zone" not in payload.model_fields_set:
        return
    normalized_zone = (
        normalize_dynamic_zone(payload.dynamic_zone)
        if isinstance(payload.dynamic_zone, dict)
        else None
    )
    world_exit.dynamic_zone = normalized_zone
    flag_modified(world_exit, "dynamic_zone")
    if normalized_zone:
        world_exit.to_scene_id = build_dynamic_placeholder_scene_id(
            normalized_zone["zone_id"], normalized_zone.get("depth", 1)
        )


def _update_exit_flags(world_exit: WorldExit, payload: EntityUpdateRequest) -> None:
    """Lock, reveal, companion, travel and opening hour settings of an exit."""
    if given(payload, "locked"):
        world_exit.is_locked = bool(payload.locked)
    if given(payload, "revealed"):
        world_exit.is_revealed = bool(payload.revealed)
    if given(payload, "companions_allowed"):
        world_exit.companions_allowed = payload.companions_allowed is not False
    if given(payload, "travel_minutes"):
        world_exit.travel_minutes = normalize_travel_minutes(payload.travel_minutes)
    if given(payload, "travel_label"):
        world_exit.travel_label = normalize_travel_label(payload.travel_label)
    if given(payload, "access"):
        world_exit.access = normalize_access(payload.access)
    if given(payload, "checks"):
        world_exit.checks = normalize_checks(payload.checks)


async def update_exit(
    db: AsyncSession, template_id: str, adv: AdventureTemplate, payload: EntityUpdateRequest
) -> None:
    res = await db.execute(
        select(WorldExit).where(
            WorldExit.template_id == template_id, WorldExit.id == payload.target_id
        )
    )
    world_exit = res.scalars().first()
    if not world_exit:
        return
    previous_to_scene_id = world_exit.to_scene_id
    if given(payload, "name"):
        label = str(payload.name or "").strip()
        if not label:
            raise HTTPException(status_code=400, detail="Exit label is required.")
        world_exit.label = label
    _update_exit_flags(world_exit, payload)
    if given(payload, "description"):
        world_exit.lock_description = payload.description
    if given(payload, "exit_type"):
        world_exit.exit_type = payload.exit_type
    _update_exit_dynamic_zone(world_exit, payload)
    copy_scripts(world_exit, payload, EXIT_SCRIPT_FIELDS)
    if any(given(payload, f) for f in _LOCK_FIELDS):
        _update_exit_lock(world_exit, payload)
    _sync_exit_manifest(adv, world_exit, previous_to_scene_id)
