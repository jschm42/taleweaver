"""Serializes the editor world state (scenes, entities, exits, protagonist)."""

import logging
from types import SimpleNamespace
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import (
    _get_owned_adventure_or_404,
    _is_npc_entity,
    _is_object_entity,
    _resolve_library_image_url,
)
from backend.api.routes.adventures.schemas import (
    AdventureTemplateDebugResponse,
)
from backend.api.routes.adventures.session_items import backfill_avatar_items_from_template_entities
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.global_settings import apply_global_settings
from backend.engine.attitudes.core import authored_attitude
from backend.engine.characters.character import TRIGGER_LIMITS
from backend.engine.characters.character_view import CharacterAvatar
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import load_roster
from backend.engine.characters.storage import protagonist_block
from backend.engine.conversations.npc_fields import conversation_fields
from backend.engine.interaction.location_context import normalize_npc_type
from backend.engine.media.media_engine import MediaEngine
from backend.engine.rules.action_guards import action_guards_of
from backend.engine.rules.item_resources import item_resource_of
from backend.engine.rules.item_stacks import STACK_HOOK_FIELDS, item_stack_of
from backend.engine.rules.item_tags import item_tags_of
from backend.engine.rules.npc_memory import memory_slots
from backend.engine.rules.npc_routines import routine_fields
from backend.engine.rules.pool_npc import POOL_NPC_KEY, is_pool_npc
from backend.engine.rules.resting import time_skip_of
from backend.engine.rules.scene_image_variants import map_variants
from backend.engine.rules.status_effects import (
    CONSUMABLE_STATUS_LIST_FIELDS,
    extract_consumable_status_fields,
)
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.world.scene_fields import SCENE_SCRIPT_FIELDS
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Editor"])


_EXIT_SCRIPT_FIELDS = (
    "unlock_expression",
    "on_unlock_success_script",
    "on_unlock_success_text",
    "on_unlock_failure_script",
    "on_unlock_failure_text",
    "on_open_exit_script",
    "on_open_exit_text",
    "on_exit_used_script",
    "on_exit_used_text",
)
# Object metadata keys flattened onto the payload as strings for the editor UI.
_OBJECT_METADATA_FIELDS = (
    "code_to_unlock",
    "item_to_unlock",
    "rule_to_unlock",
    "unlock_expression",
    "on_unlock_success_script",
    "on_unlock_success_text",
    "on_unlock_failure_script",
    "on_unlock_failure_text",
    "on_items_added_script",
    "on_items_added_text",
    "on_items_removed_script",
    "on_items_removed_text",
    "on_read_script",
    "on_read_text",
    "craft_guard_expression",
    "on_craft_success_script",
    "on_craft_success_text",
    "on_craft_failure_script",
    "on_craft_failure_text",
    "on_equip_script",
    "on_equip_text",
    "on_unequip_script",
    "on_unequip_text",
    "on_consume_script",
    "on_consume_text",
    "on_depleted_script",
    "on_depleted_text",
    *STACK_HOOK_FIELDS,
)
# NPC trigger fields live in metadata_json; the editor form reads them flat. Without them the
# form opened empty and saving the NPC wiped its scripts.
_NPC_METADATA_FIELDS = (
    "on_interact_script",
    "on_interact_text",
    "on_defeat_script",
    "on_defeat_text",
    "on_protagonist_enters_scene_script",
    "on_protagonist_enters_scene_text",
    "on_receive_item_script",
    "on_receive_item_text",
    "on_recruit_success_script",
    "on_recruit_success_text",
    "on_recruit_failure_script",
    "on_recruit_failure_text",
    "reveal_guard_expression",
)
_OBJECT_STAT_LABELS = (
    ("stat_modifier_strength", "STR"),
    ("stat_modifier_dexterity", "DEX"),
    ("stat_modifier_intelligence", "INT"),
    ("stat_modifier_wisdom", "WIS"),
    ("stat_modifier_charisma", "CHA"),
    ("stat_modifier_armor_class", "AC"),
)
_LOCK_KEYS = ("code_to_unlock", "item_to_unlock", "rule_to_unlock", "unlock_expression")


def _text_fields(source: Any, fields: tuple[str, ...]) -> dict[str, str]:
    getter = source.get if isinstance(source, dict) else lambda f: getattr(source, f, "")
    return {field: str(getter(field) or "") for field in fields}


def _scene_extras(scene: WorldScene, data: dict[str, Any]) -> dict[str, Any]:
    decor = data.get("decorative_objects")
    decor = decor if isinstance(decor, list) else []
    return {
        "decorative_objects": [str(d) for d in decor if isinstance(d, (str, int, float))],
        "dynamic_zone": getattr(scene, "dynamic_zone", None),
        **_text_fields(scene, SCENE_SCRIPT_FIELDS),
    }


def _exit_extras(world_exit: WorldExit, _data: dict[str, Any]) -> dict[str, Any]:
    return {
        **_text_fields(world_exit, _EXIT_SCRIPT_FIELDS),
        "dynamic_zone": getattr(world_exit, "dynamic_zone", None),
    }


def _adventure_extras(adventure: AdventureTemplate, _data: dict[str, Any]) -> dict[str, Any]:
    return {
        "scripts": list(getattr(adventure, "scripts", []) or []),
        "init_script": getattr(adventure, "init_script", None),
        "dynamic_generation": getattr(adventure, "dynamic_generation", None),
        "sequence_progression_mode": getattr(adventure, "sequence_progression_mode", "linear"),
    }


def _switch_fields(metadata_json: dict[str, Any]) -> dict[str, Any]:
    switch_config = metadata_json.get("switch") or {}

    def pick(flat_key: str, nested_key: str, default: Any) -> Any:
        return metadata_json.get(flat_key) or switch_config.get(nested_key) or default

    return {
        "switch_states": pick("switch_states", "states", []),
        "switch_state_labels": pick("switch_state_labels", "state_labels", {}),
        "switch_initial_state": pick("switch_initial_state", "initial_state", ""),
        "switch_disabled_states": pick("switch_disabled_states", "disabled_states", []),
        "switch_status_text": pick("switch_status_text", "status_text", ""),
        "switch_transitions": pick("switch_transitions", "transitions", []),
        "on_success_script": pick("on_success_script", "on_success_script", ""),
        "on_failure_script": pick("on_failure_script", "on_failure_script", ""),
    }


def _object_extras(entity: WorldEntity) -> dict[str, Any]:
    metadata_json = dict(entity.metadata_json or {})
    locked = metadata_json.get("locked")
    if not isinstance(locked, bool):
        locked = any(metadata_json.get(k) for k in _LOCK_KEYS)
    consumable = extract_consumable_status_fields({}, metadata_json)
    is_consumable = str(entity.item_type or "").upper() == "CONSUMABLE"
    return {
        "stats": {
            label: getattr(entity, col)
            for col, label in _OBJECT_STAT_LABELS
            if getattr(entity, col)
        },
        **_text_fields(metadata_json, _OBJECT_METADATA_FIELDS),
        **{
            key: consumable[key]
            for key in CONSUMABLE_STATUS_LIST_FIELDS
            if is_consumable or consumable[key]
        },
        "locked": locked,
        "quest_item": metadata_json.get("quest_item") is True,
        "action_guards": action_guards_of(entity),
        "tags": item_tags_of(entity),
        "resource": item_resource_of(entity),
        "stack": item_stack_of(entity),
        "time_skip": time_skip_of(entity),
        "min_items": metadata_json.get("min_items"),
        "max_items": metadata_json.get("max_items"),
        **_switch_fields(metadata_json),
    }


def _entity_extras(entity: WorldEntity, _data: dict[str, Any]) -> dict[str, Any]:
    """Group stats for easier frontend access."""
    if entity.entity_type == "NPC":
        return {
            "npc_type": normalize_npc_type(entity.npc_type),
            "stats": {"hp": entity.hp, "mana": entity.mana, "stamina": entity.stamina},
            **_text_fields(dict(entity.metadata_json or {}), _NPC_METADATA_FIELDS),
            "memory_slots": memory_slots(entity.metadata_json),
            "attitude": authored_attitude(entity.metadata_json),
            **conversation_fields(entity.metadata_json),
            **routine_fields(entity.metadata_json),
            POOL_NPC_KEY: is_pool_npc(entity.metadata_json),
        }
    if entity.entity_type == "OBJECT":
        return _object_extras(entity)
    return {}


_EXTRAS_BY_TYPE = (
    (WorldScene, _scene_extras),
    (WorldExit, _exit_extras),
    (AdventureTemplate, _adventure_extras),
    (WorldEntity, _entity_extras),
)


def _serialize_model(obj):
    if not obj:
        return None
    data = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
    for model_type, extras in _EXTRAS_BY_TYPE:
        if isinstance(obj, model_type):
            data.update(extras(obj, data))
    return data


def _protagonist_view(
    character: Optional[dict[str, Any]], entities: list[WorldEntity]
) -> Optional[dict[str, Any]]:
    """The preselected character in the old avatar payload shape, items as full item dicts."""
    if not character:
        return None
    view = CharacterAvatar(None, character)
    payload: dict[str, Any] = {
        **protagonist_block(character),
        "id": character["id"],
        "stats": view.stats,
        **{key: character[key] for key in TRIGGER_LIMITS},
    }
    entities_by_id = {ent.id: ent for ent in entities if getattr(ent, "id", None)}
    items_view = SimpleNamespace(inventory=view.inventory, equipment=view.equipment)
    if entities_by_id:
        backfill_avatar_items_from_template_entities(items_view, entities_by_id)
    payload["inventory"] = items_view.inventory
    payload["equipment"] = items_view.equipment
    return payload


async def _build_adventure_editor_assets(
    template_id: str, db: AsyncSession
) -> AdventureTemplateDebugResponse:
    """Builds full world/editor asset state for a specific adventure."""
    adv_res = await db.execute(select(AdventureTemplate).where(AdventureTemplate.id == template_id))
    adventure = adv_res.scalars().first()
    if not adventure:
        raise HTTPException(status_code=404, detail="AdventureTemplate not found")

    try:
        await MediaEngine.ensure_thumbnails(template_id)
    except Exception as exc:
        logger.warning("Thumbnail ensure failed for adventure %s: %s", template_id, exc)

    scene_res = await db.execute(
        select(WorldScene).where(
            WorldScene.template_id == template_id,
            WorldScene.session_id.is_(None),
        )
    )
    scenes = scene_res.scalars().all()

    exit_res = await db.execute(
        select(WorldExit).where(
            WorldExit.template_id == template_id,
            WorldExit.session_id.is_(None),
        )
    )
    exits = exit_res.scalars().all()

    entity_res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
        )
    )
    entities = entity_res.scalars().all()

    # Self-heal: If world tables have no scenes yet but original_manifest has world data, restore them
    if (
        not scenes
        and isinstance(adventure.original_manifest, dict)
        and adventure.original_manifest.get("scenes")
    ):
        try:
            from backend.engine.world.world_generator import WorldGenerator
            from backend.models.user import User

            user = None
            if adventure.owner_id:
                user_res = await db.execute(select(User).where(User.id == adventure.owner_id))
                user = await apply_global_settings(db, user_res.scalars().first())
            await WorldGenerator.apply_manifest(
                db=db,
                template_id=template_id,
                manifest_dict=adventure.original_manifest,
                user=user,
            )
            adventure.is_ready = True
            adventure.creation_status = "Ready"
            await db.commit()

            scene_res = await db.execute(
                select(WorldScene).where(
                    WorldScene.template_id == template_id,
                    WorldScene.session_id.is_(None),
                )
            )
            scenes = scene_res.scalars().all()
            exit_res = await db.execute(
                select(WorldExit).where(
                    WorldExit.template_id == template_id,
                    WorldExit.session_id.is_(None),
                )
            )
            exits = exit_res.scalars().all()
            entity_res = await db.execute(
                select(WorldEntity).where(
                    WorldEntity.template_id == template_id,
                    WorldEntity.session_id.is_(None),
                )
            )
            entities = entity_res.scalars().all()
        except Exception as exc:
            logger.warning(
                "Failed to auto-restore template entities from manifest for %s: %s",
                template_id,
                exc,
            )

    # Heal stale library image URLs (e.g. slug changed after import/reuse) without failing the editor UI.
    for scene in scenes:
        scene.image_url = _resolve_library_image_url(getattr(scene, "image_url", None))
        scene.image_variants = map_variants(scene.image_variants, _resolve_library_image_url)
    for ent in entities:
        ent.image_url = _resolve_library_image_url(getattr(ent, "image_url", None))

    # Read only: an adventure of the old hero model is shown as its characters, not stored.
    characters, selection = await load_roster(db, adventure)
    protagonist_payload = _protagonist_view(
        find_preset(characters, selection["default_hero_id"]), list(entities)
    )

    db_scenes = [
        _serialize_model(s)
        for s in scenes
        if not str(getattr(s, "id", "") or "").strip().upper().startswith("DYN_")
    ]
    db_npcs = [_serialize_model(ent) for ent in entities if _is_npc_entity(ent)]
    db_objects = [_serialize_model(ent) for ent in entities if _is_object_entity(ent)]
    db_exits = [_serialize_model(ex) for ex in exits]

    adventure_payload = _serialize_model(adventure) or {}
    adventure_payload["character_presets"] = characters
    adventure_payload["character_selection"] = selection
    adventure_payload.pop("starting_kit_extras", None)
    adventure_payload["start_scene_id"] = await AdventureLogic.resolve_initial_scene_id(
        db, template_id
    )

    return AdventureTemplateDebugResponse(
        adventure=adventure_payload,
        protagonist=protagonist_payload,
        characters=characters,
        scenes=db_scenes,
        npcs=db_npcs,
        objects=db_objects,
        exits=db_exits,
        entities_all=[_serialize_model(ent) for ent in entities],
    )


@router.get("/{template_id}/editor/assets", response_model=AdventureTemplateDebugResponse)
async def get_adventure_editor_assets(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns full world/editor asset data for the AdventureTemplate Editor UI (owner only)."""
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    return await _build_adventure_editor_assets(template_id, db)


@router.get("/{template_id}/debug", response_model=AdventureTemplateDebugResponse)
async def get_adventure_debug(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Legacy debug endpoint (owner only)."""
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    return await _build_adventure_editor_assets(template_id, db)
