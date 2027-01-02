"""Creates template NPCs and objects; shared by the editor's Create dialog and the World-Builder."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import (
    _ensure_template_scene_exists,
    _sanitize_object_id,
)
from backend.api.routes.adventures.editing.entity_update.item import hide_recipe_results
from backend.api.routes.adventures.editing.entity_update.item_holders import take_new_items
from backend.api.routes.adventures.editing.entity_update.item_metadata import (
    _SWITCH_FLAT_KEYS,
    validated_switch,
)
from backend.api.routes.adventures.editing.schemas import ITEM_STAT_MODIFIERS, EntityCreateRequest
from backend.engine.interaction.location_context import normalize_npc_type
from backend.engine.media.image_prompt_context import clean_appearance
from backend.engine.rules.action_guards import (
    ACTION_GUARDS_KEY,
    guard_syntax_errors,
    normalize_action_guards,
)
from backend.engine.rules.crafting_recipes import KEPT_FIELD, RESULT_FIELD, normalize_ids
from backend.engine.rules.item_resources import ITEM_RESOURCE_KEY, store_item_resource
from backend.engine.rules.item_stacks import ITEM_STACK_KEY, STACK_HOOK_FIELDS, store_item_stack
from backend.engine.rules.item_tags import ITEM_TAGS_KEY, store_item_tags
from backend.engine.rules.resting import TIME_SKIP_KEY, store_time_skip
from backend.engine.rules.status_effects import (
    normalize_consumable_apply_list,
    normalize_id_list,
    normalize_tag_list,
)
from backend.engine.scripting.sandbox import SafeAstInterpreter
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldScene


def _apply_consumable_text_field(
    metadata_json: dict[str, object], field: str, raw: object, *, validate_script: bool = False
) -> None:
    if raw is None:
        return
    cleaned = str(raw or "").strip()
    if not cleaned:
        metadata_json.pop(field, None)
        return
    if validate_script:
        errors = SafeAstInterpreter.check_syntax(cleaned)
        if errors:
            raise HTTPException(status_code=400, detail=f"{field} has invalid syntax ({errors[0]})")
    metadata_json[field] = cleaned


def _apply_item_action_guards_create(
    metadata_json: dict[str, object], payload: EntityCreateRequest, item_type: str | None
) -> None:
    if item_type == "CONSTRUCTABLE":
        metadata_json.pop(ACTION_GUARDS_KEY, None)
        return
    raw = (
        payload.action_guards
        if payload.action_guards is not None
        else metadata_json.get(ACTION_GUARDS_KEY)
    )
    if raw is None:
        return
    guards = normalize_action_guards(raw)
    errors = guard_syntax_errors(guards)
    if errors:
        action, err = errors[0]
        raise HTTPException(
            status_code=400, detail=f"action_guards.{action} has invalid syntax ({err})"
        )
    if guards:
        metadata_json[ACTION_GUARDS_KEY] = guards
    else:
        metadata_json.pop(ACTION_GUARDS_KEY, None)


def _apply_item_switch_create_metadata(
    metadata_json: dict[str, object], item_type: str | None
) -> None:
    """Validates a switch block on non-CONSTRUCTABLE items and strips it from recipes."""
    if item_type == "CONSTRUCTABLE":
        for key in ("switch", "on_success_script", "on_failure_script", *_SWITCH_FLAT_KEYS):
            metadata_json.pop(key, None)
        return
    raw_switch = metadata_json.get("switch")
    if item_type in {"SWITCH", "CONTAINER_SWITCH"} or (isinstance(raw_switch, dict) and raw_switch):
        switch_dict = raw_switch if isinstance(raw_switch, dict) else {}
        metadata_json["switch"] = validated_switch(dict(switch_dict))
        for key in _SWITCH_FLAT_KEYS:
            metadata_json.pop(key, None)


def _apply_item_resource_create(
    metadata_json: dict[str, object], payload: EntityCreateRequest, item_type: str | None
) -> None:
    if item_type == "CONSTRUCTABLE":
        metadata_json.pop(ITEM_RESOURCE_KEY, None)
        metadata_json.pop("on_depleted_script", None)
        metadata_json.pop("on_depleted_text", None)
        return
    raw_res = (
        payload.resource if payload.resource is not None else metadata_json.get(ITEM_RESOURCE_KEY)
    )
    if raw_res is not None:
        store_item_resource(metadata_json, raw_res, str(item_type or ""))
    _apply_consumable_text_field(
        metadata_json, "on_depleted_script", payload.on_depleted_script, validate_script=True
    )
    _apply_consumable_text_field(metadata_json, "on_depleted_text", payload.on_depleted_text)


def _apply_item_stack_create(
    metadata_json: dict[str, object], payload: EntityCreateRequest, item_type: str | None
) -> None:
    for field in STACK_HOOK_FIELDS:
        _apply_consumable_text_field(
            metadata_json,
            field,
            getattr(payload, field),
            validate_script=field.endswith("_script"),
        )
    raw = payload.stack if payload.stack is not None else metadata_json.get(ITEM_STACK_KEY)
    store_item_stack(metadata_json, raw, item_type)


def _apply_consumable_create_metadata(
    metadata_json: dict[str, object], payload: EntityCreateRequest
) -> None:
    """Stores normalized consumable effects, status triggers, and consume hooks on creation."""
    if payload.effects is not None:
        metadata_json["effects"] = payload.effects
    list_normalizers = (
        ("apply_status_effects", normalize_consumable_apply_list),
        ("cure_status_effects", normalize_id_list),
        ("cure_categories", normalize_tag_list),
        ("cure_tags", normalize_tag_list),
    )
    for field, normalizer in list_normalizers:
        raw_val = getattr(payload, field)
        if raw_val is None:
            continue
        cleaned = normalizer(raw_val)
        if cleaned:
            metadata_json[field] = cleaned
        else:
            metadata_json.pop(field, None)
    _apply_consumable_text_field(
        metadata_json, "on_consume_script", payload.on_consume_script, validate_script=True
    )
    _apply_consumable_text_field(metadata_json, "on_consume_text", payload.on_consume_text)


async def create_template_entity(
    db: AsyncSession, template_id: str, payload: EntityCreateRequest
) -> WorldEntity:
    """Validates and adds a new template NPC/object (HTTP 400/409 on bad input; no commit)."""
    entity_id = _sanitize_object_id(payload.entity_id, "entity_id")
    scene_id = _sanitize_object_id(payload.scene_id, "scene_id")
    await _ensure_template_scene_exists(db, template_id, scene_id)

    name = str(payload.name or "").strip()
    description = str(payload.description or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    if not description:
        raise HTTPException(status_code=400, detail="description is required")

    existing_ent = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
            WorldEntity.id == entity_id,
        )
    )
    if existing_ent.scalars().first():
        raise HTTPException(status_code=409, detail="entity_id already exists")

    existing_scene = await db.execute(
        select(WorldScene).where(
            WorldScene.template_id == template_id,
            WorldScene.session_id.is_(None),
            WorldScene.id == entity_id,
        )
    )
    if existing_scene.scalars().first():
        raise HTTPException(status_code=409, detail="ID already exists as a scene")

    item_type = (
        str(payload.item_type or "").strip().upper() if payload.entity_type == "OBJECT" else None
    )
    metadata_json = dict(payload.metadata_json or {})
    if item_type == "CONSTRUCTABLE":
        metadata_json[RESULT_FIELD] = normalize_ids(payload.result_item_ids)
        metadata_json[KEPT_FIELD] = normalize_ids(payload.kept_ingredients)
    _apply_item_switch_create_metadata(metadata_json, item_type)
    _apply_item_action_guards_create(metadata_json, payload, item_type)
    if payload.entity_type == "OBJECT":
        raw_tags = payload.tags if payload.tags is not None else metadata_json.get(ITEM_TAGS_KEY)
        if raw_tags is not None:
            store_item_tags(metadata_json, raw_tags)
        _apply_item_resource_create(metadata_json, payload, item_type)
        _apply_item_stack_create(metadata_json, payload, item_type)
        store_time_skip(
            metadata_json, payload.time_skip or metadata_json.get(TIME_SKIP_KEY), item_type
        )
    if item_type == "CONSUMABLE":
        _apply_consumable_create_metadata(metadata_json, payload)

    default_portable = item_type not in {"STATIC", "SWITCH", "CONTAINER_SWITCH", "TIME_SKIP"}
    entity = WorldEntity(
        id=entity_id,
        template_id=template_id,
        session_id=None,
        entity_type=payload.entity_type,
        name=name,
        description=description,
        appearance=clean_appearance(payload.appearance),
        current_scene_id=scene_id,
        image_url=str(payload.image_url or "").strip() or None,
        item_type=item_type,
        is_hidden=True
        if item_type == "CONSTRUCTABLE"
        else (bool(payload.is_hidden) if payload.is_hidden is not None else False),
        reveal_rule=str(payload.reveal_rule or "").strip() or None,
        is_portable=bool(payload.is_portable)
        if payload.is_portable is not None
        else default_portable,
        goal=str(payload.goal or "").strip() or None,
        character=str(payload.character or "").strip() or None,
        npc_type=normalize_npc_type(payload.npc_type) if payload.entity_type == "NPC" else None,
        hp=payload.hp,
        max_hp=payload.hp,
        mana=payload.mana,
        max_mana=payload.mana,
        stamina=payload.stamina,
        max_stamina=payload.stamina,
        is_killable=bool(payload.is_killable) if payload.is_killable is not None else True,
        moveable=bool(payload.moveable) if payload.moveable is not None else False,
        movement_type="MOVABLE" if payload.moveable else "STATIONARY",
        allowed_scenes=list(payload.allowed_scenes or []),
        notes=str(payload.notes).strip() if payload.notes else None,
        metadata_json=metadata_json,
        inventory=list(payload.inventory or []),
        wearable_slots=payload.wearable_slots,
        combination_ingredients=payload.combination_ingredients,
        **{field: getattr(payload, field) for field in ITEM_STAT_MODIFIERS},
    )
    db.add(entity)
    adventure = await db.get(AdventureTemplate, template_id)
    if entity.inventory and adventure is not None:
        await take_new_items(db, adventure, entity, None)
    await hide_recipe_results(db, template_id, entity)
    return entity
