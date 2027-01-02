"""Applies AI fix proposal patches to the adventure template."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.editing.ai_fix_limits import (
    DECORATIVE_OBJECT_MAX,
    DECORATIVE_OBJECTS_COUNT,
    READABLE_DESCRIPTION_MAX,
    TEXT_LOG_CONTENT_MAX,
    length_violations,
)
from backend.api.routes.adventures.editing.ai_fix_scripts import (
    EXIT_SCRIPT_FIELDS,
    NPC_SCRIPT_FIELDS,
    OBJECT_SCRIPT_FIELDS,
    PROTAGONIST_SCRIPT_FIELDS,
    ensure_valid_scripts,
    set_columns,
    set_metadata,
)
from backend.api.routes.adventures.editing.ai_fix_sequences import patch_sequence
from backend.api.routes.adventures.editing.ai_fix_soft_rules import is_clearable_soft_rule_key
from backend.api.routes.adventures.editing.ai_fix_targets import (
    _allowed_fields_for,
    _normalize_field_value,
    _resolve_entity_target,
    _resolve_exit_target,
    _resolve_scene_target,
    is_allowed_field,
)
from backend.api.routes.adventures.editing.common import (
    _ensure_template_scene_exists,
    _get_template_avatar,
    _normalize_lock_fields,
)
from backend.api.routes.adventures.editing.entity_update.protagonist import (
    update_protagonist_scripts,
)
from backend.api.routes.adventures.editing.section_crud import patched_section_id
from backend.engine.attitudes.core import store_attitude
from backend.engine.audio.audio_library import track_id_or_none
from backend.engine.checks.authored import normalize_checks, store_authored_checks
from backend.engine.conversations.npc_fields import CONVERSATION_FIELDS, store_conversation_fields
from backend.engine.rules.action_guards import (
    ACTION_GUARDS_KEY,
    guard_syntax_errors,
    normalize_action_guards,
)
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.fast_travel import normalize_unlock_mode
from backend.engine.rules.item_resources import ITEM_RESOURCE_KEY, store_item_resource
from backend.engine.rules.item_stack_places import with_stored_places
from backend.engine.rules.item_stacks import ITEM_STACK_KEY, store_item_stack
from backend.engine.rules.item_tags import ITEM_TAGS_KEY, store_item_tags
from backend.engine.rules.npc_memory import store_memory_slots
from backend.engine.rules.npc_routines import ROUTINE_KEY, STAY_KEY, store_routine_fields
from backend.engine.rules.pool_npc import POOL_NPC_KEY, store_pool_flag
from backend.engine.rules.resting import TIME_SKIP_KEY, store_time_skip
from backend.engine.rules.spawners import normalize_spawners
from backend.engine.rules.travel_time import normalize_travel_label, normalize_travel_minutes
from backend.engine.world.scene_fields import SCENE_SCRIPT_FIELDS
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit
from backend.schemas.validation import FixProposalEntityPatch
from backend.utils.text_utils import unescape_line_breaks

logger = logging.getLogger(__name__)

_LOCK_FIELDS = ("code_to_unlock", "item_to_unlock", "rule_to_unlock")
_VITALS = {"hp": "max_hp", "mana": "max_mana", "stamina": "max_stamina"}
_TEXT_LOG_FORMATS = {"DOCUMENT", "SCROLL", "BOOK", "SIGN"}
# Optional gates where an empty string means "remove", not "missing value".
_CLEARABLE_SEQUENCE_FIELDS = frozenset(
    {
        "guard_expression",
        "completion_guard_expression",
        "activation_guard_expression",
        "required_item_id",
        "required_scene_id",
        "required_defeated_npc_id",
    }
)


def _keeps_value(target_type: str, field: str, value: Any) -> bool:
    if value is None:
        return False
    if not isinstance(value, str) or value.strip():
        return True
    return target_type == "sequence" and (
        field in _CLEARABLE_SEQUENCE_FIELDS or is_clearable_soft_rule_key(field)
    )


def _clean_updates(target_type: str, field_updates: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Keep only allowlisted, non-empty (or explicitly clearable) field updates."""
    return {
        field: value
        for field, value in (field_updates or {}).items()
        if is_allowed_field(target_type, field) and _keeps_value(target_type, field, value)
    }


def _unresolved(kind: str, raw_target_id: str) -> HTTPException:
    # ``ai_fix_apply`` treats "could not be resolved" as a stale cached proposal.
    return HTTPException(
        status_code=400,
        detail=(
            f"{kind} '{raw_target_id}' could not be resolved in this adventure. "
            "The AI reference is stale; please retry."
        ),
    )


def _merged_lock(updates: dict[str, Any], current: dict[str, Any]) -> tuple[str, str, str]:
    """Normalized (code, item, rule) with patch values taking precedence over ``current``."""
    return _normalize_lock_fields(
        code_to_unlock=str(updates.get("code_to_unlock", current.get("code_to_unlock") or "")),
        item_to_unlock=str(updates.get("item_to_unlock", current.get("item_to_unlock") or "")),
        rule_to_unlock=str(updates.get("rule_to_unlock", current.get("rule_to_unlock") or "")),
    )


async def _patch_adventure(adv: AdventureTemplate, updates: dict[str, Any]) -> None:
    for field, value in updates.items():
        setattr(adv, field, _normalize_field_value(value))


async def _patch_protagonist(
    db: AsyncSession,
    template_id: str,
    adv: AdventureTemplate,
    updates: dict[str, Any],
    character_id: Optional[str] = None,
) -> None:
    """Patches a character; ``character_id`` names it (else the preselected one)."""
    avatar = await _get_template_avatar(db, template_id, (character_id or "").strip() or None)
    if not avatar:
        raise HTTPException(status_code=400, detail="Protagonist not found for AI fix")
    scripts = {f: str(v) for f, v in updates.items() if f in PROTAGONIST_SCRIPT_FIELDS}
    update_protagonist_scripts(adv, avatar, scripts)
    for field, value in updates.items():
        if field in PROTAGONIST_SCRIPT_FIELDS:
            continue
        if field in _VITALS:
            setattr(avatar, field, int(value))
            setattr(avatar, _VITALS[field], int(value))
            continue
        setattr(avatar, field, _normalize_field_value(value))


def _decorative_objects(values: Any) -> Optional[list[str]]:
    decor: list[str] = []
    for d in values or []:
        s = str(d).strip()
        if len(s) > DECORATIVE_OBJECT_MAX:
            raise HTTPException(
                status_code=400,
                detail=f"decorative_objects entries must be <= {DECORATIVE_OBJECT_MAX} chars",
            )
        if s:
            decor.append(s)
    return decor[:DECORATIVE_OBJECTS_COUNT] or None


async def _patch_scene(
    db: AsyncSession, template_id: str, raw_target_id: str, updates: dict[str, Any]
) -> str:
    scene = await _resolve_scene_target(db=db, template_id=template_id, raw_target_id=raw_target_id)
    if scene is None:
        raise _unresolved("scene", raw_target_id)
    if "label" in updates:
        scene.label = str(updates["label"]).strip()[:120]
    if "description" in updates:
        scene.description = str(updates["description"]).strip()
    if "decorative_objects" in updates:
        scene.decorative_objects = _decorative_objects(updates["decorative_objects"])
        flag_modified(scene, "decorative_objects")
    if "audio_track_id" in updates:
        scene.audio_track_id = track_id_or_none(updates["audio_track_id"])
    if "is_respawn_point" in updates:
        scene.is_respawn_point = updates["is_respawn_point"] is True
    if "section_id" in updates:
        adv = await db.get(AdventureTemplate, template_id)
        scene.section_id = patched_section_id(adv, updates["section_id"], scene.section_id)
    _patch_travel_fields(scene, updates)
    set_columns(scene, SCENE_SCRIPT_FIELDS, updates)
    return f"scene:{scene.id}"


def _patch_exit_lock(world_exit: WorldExit, updates: dict[str, Any]) -> None:
    current = {f: getattr(world_exit, f) for f in _LOCK_FIELDS}
    code, item, rule = _merged_lock(updates, current)
    if (code or item or rule) and not str(world_exit.lock_description or "").strip():
        raise HTTPException(
            status_code=400,
            detail="A lock description is required when a code, item, or rule gate is configured on an exit.",
        )
    world_exit.code_to_unlock = code or None
    world_exit.item_to_unlock = item or None
    world_exit.rule_to_unlock = rule or None
    if "locked" not in updates:
        world_exit.is_locked = bool(code or item or rule)


_TRAVEL_NORMALIZERS = {
    "travel_minutes": normalize_travel_minutes,
    "travel_label": normalize_travel_label,
    "access": normalize_access,
    "checks": normalize_checks,
    "spawners": normalize_spawners,
    "is_fast_travel_point": lambda value: value is True,
    "fast_travel_unlock": normalize_unlock_mode,
}


def _patch_travel_fields(row: Any, updates: dict[str, Any]) -> None:
    """Travel time, opening hours, dice checks and spawners of an exit or scene (normalized)."""
    for key, normalize in _TRAVEL_NORMALIZERS.items():
        if key in updates and hasattr(row, key):
            setattr(row, key, normalize(updates[key]))


async def _patch_exit(
    db: AsyncSession, template_id: str, raw_target_id: str, updates: dict[str, Any]
) -> str:
    world_exit = await _resolve_exit_target(
        db=db, template_id=template_id, raw_target_id=raw_target_id
    )
    if world_exit is None:
        raise _unresolved("exit", raw_target_id)
    if "label" in updates:
        world_exit.label = str(updates["label"]).strip()[:120]
    if "lock_description" in updates:
        world_exit.lock_description = str(updates["lock_description"]).strip() or None
    if "exit_type" in updates:
        world_exit.exit_type = str(updates["exit_type"]).strip().lower()
    if "locked" in updates:
        world_exit.is_locked = bool(updates["locked"])
    if any(k in updates for k in _LOCK_FIELDS):
        _patch_exit_lock(world_exit, updates)
    _patch_travel_fields(world_exit, updates)
    set_columns(world_exit, EXIT_SCRIPT_FIELDS, updates)
    return f"exit:{world_exit.id}"


_SPATIAL_POSITION_MAX = 255


def _patch_placement_fields(ent: WorldEntity, updates: dict[str, Any]) -> None:
    """Visibility and position fields shared by NPCs and objects."""
    if "is_hidden" in updates:
        ent.is_hidden = bool(updates["is_hidden"])
    if "reveal_rule" in updates:
        ent.reveal_rule = str(updates["reveal_rule"] or "").strip() or None
    if "spatial_position" in updates:
        position = str(updates["spatial_position"] or "").strip()
        ent.spatial_position = position[:_SPATIAL_POSITION_MAX] or None


def _patch_npc_fields(ent: WorldEntity, updates: dict[str, Any]) -> None:
    if "goal" in updates:
        ent.goal = str(updates["goal"]).strip() or None
    if "character" in updates:
        ent.character = str(updates["character"]).strip() or None
    if "is_killable" in updates:
        ent.is_killable = bool(updates["is_killable"])
    if "moveable" in updates:
        ent.moveable = bool(updates["moveable"])
        ent.movement_type = "MOVABLE" if ent.moveable else "STATIONARY"
    if "allowed_scenes" in updates:
        ent.allowed_scenes = list(updates["allowed_scenes"] or [])
    if "notes" in updates:
        ent.notes = str(updates["notes"]).strip() or None
    set_metadata(ent, NPC_SCRIPT_FIELDS, updates)
    if updates.keys() & {"memory_slots", "attitude", "checks", "red_lines"}:
        metadata_json = dict(ent.metadata_json or {})
        store_memory_slots(
            metadata_json, updates.get("memory_slots", metadata_json.get("memory_slots"))
        )
        store_attitude(metadata_json, updates.get("attitude", metadata_json.get("attitude")))
        store_authored_checks(metadata_json, updates)
        ent.metadata_json = metadata_json
        flag_modified(ent, "metadata_json")
    if any(key in updates for key in CONVERSATION_FIELDS):
        metadata_json = dict(ent.metadata_json or {})
        store_conversation_fields(metadata_json, updates)
        ent.metadata_json = metadata_json
        flag_modified(ent, "metadata_json")
    if updates.keys() & {ROUTINE_KEY, STAY_KEY, POOL_NPC_KEY}:
        metadata_json = dict(ent.metadata_json or {})
        store_routine_fields(metadata_json, updates)
        store_pool_flag(metadata_json, updates.get(POOL_NPC_KEY))
        ent.metadata_json = metadata_json
        flag_modified(ent, "metadata_json")


def _patch_container_lock(
    metadata_json: dict[str, Any], updates: dict[str, Any], is_container: bool
) -> None:
    if not any(k in updates for k in ("locked", *_LOCK_FIELDS)):
        return
    if not is_container:
        for key in _LOCK_FIELDS:
            metadata_json.pop(key, None)
        if "locked" in updates:
            metadata_json["locked"] = bool(updates["locked"])
        return
    code, item, rule = _merged_lock(updates, metadata_json)
    metadata_json.update(code_to_unlock=code, item_to_unlock=item, rule_to_unlock=rule)
    metadata_json["locked"] = bool(updates.get("locked", code or item or rule))


def _patch_text_log(metadata_json: dict[str, Any], updates: dict[str, Any]) -> None:
    if "text_log_content" in updates:
        text = unescape_line_breaks(str(updates["text_log_content"])).strip()
        if len(text) > TEXT_LOG_CONTENT_MAX:
            raise HTTPException(
                status_code=400,
                detail=f"text_log_content must be <= {TEXT_LOG_CONTENT_MAX} chars",
            )
        metadata_json["text_log_content"] = text
    if "text_log_format" in updates:
        fmt = str(updates["text_log_format"]).strip().upper()
        if fmt not in _TEXT_LOG_FORMATS:
            raise HTTPException(status_code=400, detail="text_log_format invalid")
        metadata_json["text_log_format"] = fmt


def _patch_action_guards(
    metadata_json: dict[str, Any], updates: dict[str, Any], item_type: str
) -> None:
    if ACTION_GUARDS_KEY not in updates:
        return
    guards = (
        {} if item_type == "CONSTRUCTABLE" else normalize_action_guards(updates[ACTION_GUARDS_KEY])
    )
    errors = guard_syntax_errors(guards)
    if errors:
        action, err = errors[0]
        raise HTTPException(
            status_code=400, detail=f"action_guards.{action} has invalid syntax ({err})"
        )
    if guards:
        metadata_json[ACTION_GUARDS_KEY] = guards
        return
    metadata_json.pop(ACTION_GUARDS_KEY, None)


def _patch_object_fields(ent: WorldEntity, updates: dict[str, Any]) -> None:
    item_type = str(ent.item_type or "").upper()
    metadata_json = dict(ent.metadata_json or {})
    _patch_container_lock(metadata_json, updates, item_type in {"CONTAINER", "CONTAINER_SWITCH"})
    if item_type == "READABLE":
        _patch_text_log(metadata_json, updates)
    if "quest_item" in updates:
        if updates["quest_item"] is True:
            metadata_json["quest_item"] = True
        else:
            metadata_json.pop("quest_item", None)
    _patch_action_guards(metadata_json, updates, item_type)
    if ITEM_TAGS_KEY in updates:
        store_item_tags(metadata_json, updates[ITEM_TAGS_KEY])
    if ITEM_RESOURCE_KEY in updates:
        store_item_resource(metadata_json, updates[ITEM_RESOURCE_KEY], item_type)
    if ITEM_STACK_KEY in updates:
        stack = with_stored_places(updates[ITEM_STACK_KEY], metadata_json.get(ITEM_STACK_KEY))
        store_item_stack(metadata_json, stack, item_type)
    raw_time_skip = updates.get(TIME_SKIP_KEY) or metadata_json.get(TIME_SKIP_KEY)
    store_time_skip(metadata_json, raw_time_skip, item_type)
    store_authored_checks(metadata_json, {"checks": updates.get("checks")})
    ent.metadata_json = metadata_json
    flag_modified(ent, "metadata_json")
    set_metadata(ent, OBJECT_SCRIPT_FIELDS, updates)


def _patch_description(ent: WorldEntity, value: Any) -> None:
    text = str(value).strip()
    is_readable = ent.entity_type == "OBJECT" and str(ent.item_type or "").upper() == "READABLE"
    if is_readable and len(text) > READABLE_DESCRIPTION_MAX:
        raise HTTPException(
            status_code=400,
            detail=f"READABLE descriptions must be <= {READABLE_DESCRIPTION_MAX} chars",
        )
    ent.description = text


async def _patch_entity(
    db: AsyncSession,
    template_id: str,
    target_type: str,
    raw_target_id: str,
    updates: dict[str, Any],
) -> str:
    ent = await _resolve_entity_target(
        db=db, template_id=template_id, entity_type=target_type, raw_target_id=raw_target_id
    )
    if ent is None:
        raise _unresolved(target_type, raw_target_id)
    if "name" in updates:
        ent.name = str(updates["name"]).strip()[:120]
    if "description" in updates:
        _patch_description(ent, updates["description"])
    if "is_portable" in updates and ent.entity_type == "OBJECT":
        ent.is_portable = bool(updates["is_portable"])
    if "current_scene_id" in updates:
        new_scene = str(updates["current_scene_id"] or "").strip().upper()
        if not new_scene:
            raise HTTPException(status_code=400, detail="current_scene_id cannot be empty")
        await _ensure_template_scene_exists(db, template_id, new_scene)
        ent.current_scene_id = new_scene
    _patch_placement_fields(ent, updates)

    if ent.entity_type == "NPC":
        _patch_npc_fields(ent, updates)
    elif ent.entity_type == "OBJECT":
        _patch_object_fields(ent, updates)
    return f"{target_type}:{ent.id}"


_TargetPatcher = Callable[[AsyncSession, str, str, dict[str, Any]], Awaitable[str]]
_TARGETED_PATCHERS: dict[str, _TargetPatcher] = {
    "scene": _patch_scene,
    "exit": _patch_exit,
    "npc": lambda db, tid, raw, upd: _patch_entity(db, tid, "npc", raw, upd),
    "object": lambda db, tid, raw, upd: _patch_entity(db, tid, "object", raw, upd),
}


async def _apply_proposal_patch(
    *,
    db: AsyncSession,
    template_id: str,
    adv: AdventureTemplate,
    patch: FixProposalEntityPatch,
) -> Optional[str]:
    """Apply a single FixProposalEntityPatch. Returns a 'type:id' tag on success."""
    if not _allowed_fields_for(patch.target_type):
        raise HTTPException(
            status_code=400, detail=f"Unsupported target_type '{patch.target_type}'"
        )
    updates = _clean_updates(patch.target_type, patch.field_updates)
    if not updates:
        return None
    # Item-type specific limits (READABLE descriptions) are checked once the entity is resolved.
    violations = length_violations(patch.target_type, updates)
    if violations:
        raise HTTPException(status_code=400, detail=f"Field too long: {violations[0]}")
    ensure_valid_scripts(patch.target_type, updates)

    target_tag = f"{patch.target_type}:{patch.target_id or ''}"
    if patch.target_type == "adventure":
        await _patch_adventure(adv, updates)
        return target_tag
    if patch.target_type == "protagonist":
        await _patch_protagonist(db, template_id, adv, updates, patch.target_id)
        return target_tag

    raw_target_id = str(patch.target_id or "").strip()
    if not raw_target_id:
        raise HTTPException(
            status_code=400,
            detail=f"{patch.target_type} patch is missing target_id",
        )
    if patch.target_type == "sequence":
        return patch_sequence(adv, raw_target_id, updates)
    patcher = _TARGETED_PATCHERS.get(patch.target_type)
    if patcher is None:
        raise HTTPException(
            status_code=400, detail=f"Unsupported target_type '{patch.target_type}'"
        )
    return await patcher(db, template_id, raw_target_id, updates)
