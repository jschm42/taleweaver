"""Row cloning shared by "start a session" and "copy a session"."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from backend.engine.rules.item_logic import normalize_equipment_keys
from backend.engine.rules.pool_npc import session_placement
from backend.engine.sessions.session_assets import (
    copy_data_asset_to_session,
    copy_scene_variants_to_session,
)
from backend.engine.world.exit_fields import exit_content
from backend.engine.world.scene_fields import scene_content
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

_AVATAR_FIELDS = (
    "name",
    "role",
    "description",
    "profile_image",
    "voice",
    "hp",
    "max_hp",
    "stamina",
    "max_stamina",
    "mana",
    "max_mana",
    "strength",
    "dexterity",
    "intelligence",
    "wisdom",
    "charisma",
    "armor_class",
)
_ENTITY_FIELDS = (
    "id",
    "entity_type",
    "name",
    "description",
    "appearance",
    "voice",
    "goal",
    "character",
    "current_scene_id",
    "spatial_position",
    "item_type",
    "wearable_slots",
    "is_hidden",
    "reveal_rule",
    "is_portable",
    "combination_ingredients",
    "reveals_item_id",
    "is_final_state",
    "state_comment",
    "npc_type",
    "movement_type",
    "notes",
    "hp",
    "max_hp",
    "mana",
    "max_mana",
    "stamina",
    "max_stamina",
    "stat_modifier_strength",
    "stat_modifier_dexterity",
    "stat_modifier_intelligence",
    "stat_modifier_wisdom",
    "stat_modifier_charisma",
    "stat_modifier_armor_class",
    "is_attackable",
    "is_killable",
)


def clone_avatar(source: Avatar, user_id: str, template_id: Optional[str]) -> Avatar:
    return Avatar(
        user_id=user_id,
        template_id=template_id,
        **{field: getattr(source, field) for field in _AVATAR_FIELDS},
        stats=deepcopy(source.stats or {}),
        inventory=deepcopy(source.inventory or []),
        equipment=normalize_equipment_keys(source.equipment),
        status_effects=deepcopy(source.status_effects or []),
    )


def clone_scene(scene: WorldScene, session_id: str, asset_cache: dict[str, str]) -> WorldScene:
    """Session copy of a scene with its images copied into the session's folder."""
    image_url = copy_data_asset_to_session(session_id, "scenes", scene.image_url, asset_cache)
    return WorldScene(
        **scene_content(scene),
        session_id=session_id,
        template_id=None,
        image_url=image_url or scene.image_url,
        image_variants=copy_scene_variants_to_session(
            session_id, scene.image_variants, asset_cache
        ),
    )


def clone_exit(exit_row: WorldExit, session_id: str) -> WorldExit:
    return WorldExit(
        session_id=session_id,
        template_id=None,
        **exit_content(exit_row),
    )


def _is_moveable(entity: WorldEntity) -> bool:
    if entity.moveable is not None:
        return bool(entity.moveable)
    return str(entity.movement_type or "").upper() == "MOVABLE"


def clone_entity(
    entity: WorldEntity, session_id: str, image_url: Optional[str], **overrides: Any
) -> WorldEntity:
    """Session copy of an entity; ``overrides`` set fields that differ per caller.

    A pool NPC waits out of the game: only its copies appear.
    """
    values: dict[str, Any] = {field: getattr(entity, field) for field in _ENTITY_FIELDS}
    values.update(
        session_id=session_id,
        template_id=None,
        image_url=image_url or entity.image_url,
        moveable=_is_moveable(entity),
        allowed_scenes=deepcopy(entity.allowed_scenes) if entity.allowed_scenes else [],
        inventory=deepcopy(entity.inventory),
        metadata_json=deepcopy(entity.metadata_json),
    )
    values.update(overrides)
    values.update(session_placement(entity))
    return WorldEntity(**values)
