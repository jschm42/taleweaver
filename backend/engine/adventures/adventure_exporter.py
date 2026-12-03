import io
import json
import logging
import os
import zipfile
from copy import deepcopy
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.adventure_format import CURRENT_VERSION
from backend.core.adventure_identity import new_origin_id
from backend.core.config import settings
from backend.core.manifest_extensions import EXTENSIONS_KEY, manifest_extensions
from backend.core.npc_extensions import split_npc_extensions
from backend.engine.characters.transfer import export_hero_section
from backend.engine.conversations.settings import normalize_conversation_settings
from backend.engine.cutscenes.transfer import localized_cutscenes
from backend.engine.sessions.start_scene import resolve_initial_scene_id
from backend.engine.world.sections import normalize_sections
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from backend.utils.path_security import data_url_to_local_path

logger = logging.getLogger(__name__)

_ENTITY_BASE_KEYS = {
    "id",
    "entity_type",
    "name",
    "description",
    "appearance",
    "current_scene_id",
    "spatial_position",
    "image_url",
}

_OBJECT_ENTITY_KEYS = {
    "item_type",
    "wearable_slots",
    "is_in_inventory",
    "is_hidden",
    "reveal_rule",
    "unlock_rule",
    "is_portable",
    "combination_ingredients",
    "reveals_item_id",
    "is_final_state",
    "state_comment",
    "stat_modifier_strength",
    "stat_modifier_dexterity",
    "stat_modifier_intelligence",
    "stat_modifier_wisdom",
    "stat_modifier_charisma",
    "stat_modifier_armor_class",
    "inventory",
    "metadata_json",
    "hp_change",
    "stamina_change",
    "mana_change",
    "text_log_content",
    "text_log_format",
    "code_to_unlock",
    "item_to_unlock",
    "rule_to_unlock",
    "switch_states",
    "switch_initial_state",
    "switch_transitions",
    "switch_outcomes",
    "on_pickup_script",
    "on_pickup_text",
    "on_drop_script",
    "on_drop_text",
    "on_equip_script",
    "on_equip_text",
    "on_unequip_script",
    "on_unequip_text",
    "on_interact_script",
    "on_interact_text",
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
}

_NPC_ENTITY_KEYS = {
    "is_hidden",
    "reveal_rule",
    "npc_type",
    "movement_type",
    "moveable",
    "allowed_scenes",
    "notes",
    "goal",
    "character",
    "hp",
    "max_hp",
    "mana",
    "max_mana",
    "stamina",
    "max_stamina",
    "voice",
    "is_attackable",
    "is_killable",
    "inventory",
    "metadata_json",
    "on_defeat_script",
    "on_defeat_text",
    "on_protagonist_enters_scene_script",
    "on_protagonist_enters_scene_text",
    "on_interact_script",
    "on_interact_text",
    "on_receive_item_script",
    "on_receive_item_text",
    "on_recruit_success_script",
    "on_recruit_success_text",
    "on_recruit_failure_script",
    "on_recruit_failure_text",
    "reveal_guard_expression",
}

_SYSTEM_ENTITY_KEYS = {"pk", "session_id", "created_at", "updated_at", "template_id"}

_STAT_MODIFIER_KEYS = {
    "stat_modifier_strength",
    "stat_modifier_dexterity",
    "stat_modifier_intelligence",
    "stat_modifier_wisdom",
    "stat_modifier_charisma",
    "stat_modifier_armor_class",
}


def _ensure_within_data_dir(path: str) -> str:
    """Validate that a path resolves inside DATA_DIR and return absolute path."""
    data_root = os.path.abspath(settings.DATA_DIR)
    resolved = os.path.abspath(path)
    try:
        if os.path.commonpath([resolved, data_root]) != data_root:
            raise ValueError("Resolved path escapes DATA_DIR.")
    except ValueError as exc:
        raise ValueError("Invalid path: cannot resolve against DATA_DIR.") from exc
    return resolved


def _safe_data_path(*parts: str) -> str:
    """Build a safe path rooted at DATA_DIR."""
    return _ensure_within_data_dir(os.path.join(settings.DATA_DIR, *parts))


def _safe_zip_asset_name(path: str) -> str:
    """Return a flattened safe asset name for zip entries."""
    base = os.path.basename(path or "")
    return base or "asset"


def _prune_none(value: Any) -> Any:
    """Recursively drop None values while preserving falsy values like 0 and False."""
    if isinstance(value, dict):
        return {k: _prune_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_prune_none(v) for v in value if v is not None]
    return value


_INLINE_OBJECT_SCRIPT_KEYS = (
    "on_pickup_script",
    "on_pickup_text",
    "on_drop_script",
    "on_drop_text",
    "on_equip_script",
    "on_equip_text",
    "on_unequip_script",
    "on_unequip_text",
    "on_interact_script",
    "on_interact_text",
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
)


def _extract_item_script_metadata(metadata: dict[str, Any], filtered: dict[str, Any]) -> None:
    for script_key in _INLINE_OBJECT_SCRIPT_KEYS:
        val = metadata.pop(script_key, None)
        if val:
            filtered[script_key] = val


def _extract_item_switch_metadata(
    metadata: dict[str, Any], filtered: dict[str, Any], item_type: str
) -> None:
    if item_type in {"SWITCH", "CONTAINER_SWITCH"}:
        switch_config = metadata.pop("switch", {})
        if not isinstance(switch_config, dict):
            switch_config = {}
        filtered["switch_states"] = (
            switch_config.get("states") or metadata.pop("switch_states", []) or []
        )
        filtered["switch_state_labels"] = dict(switch_config.get("state_labels") or {})
        filtered["switch_initial_state"] = (
            switch_config.get("initial_state") or metadata.pop("switch_initial_state", "") or ""
        )
        filtered["switch_disabled_states"] = (
            switch_config.get("disabled_states") or metadata.pop("switch_disabled_states", []) or []
        )
        filtered["switch_status_text"] = (
            switch_config.get("status_text") or metadata.pop("switch_status_text", "") or ""
        )
        filtered["switch_transitions"] = (
            switch_config.get("transitions") or metadata.pop("switch_transitions", []) or []
        )
        filtered["switch_outcomes"] = switch_config.get("outcomes") or []
        filtered["on_success_script"] = (
            switch_config.get("on_success_script") or metadata.pop("on_success_script", "") or ""
        )
        filtered["on_failure_script"] = (
            switch_config.get("on_failure_script") or metadata.pop("on_failure_script", "") or ""
        )
        return
    metadata.pop("switch", None)
    metadata.pop("switch_states", None)
    metadata.pop("switch_initial_state", None)
    metadata.pop("switch_disabled_states", None)
    metadata.pop("switch_status_text", None)
    metadata.pop("switch_transitions", None)
    metadata.pop("on_success_script", None)
    metadata.pop("on_failure_script", None)


# Metadata keys that only containers keep in an export.
_CONTAINER_ONLY_KEYS = (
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
    "min_items",
    "max_items",
)


def _export_container_metadata(
    filtered: dict[str, Any], metadata: dict[str, Any], is_container: bool
) -> None:
    """Lifts a container's lock fields to the top level; other items drop container keys."""
    raw_locked = metadata.pop("locked", None)
    if is_container:
        for lock_key in ("code_to_unlock", "item_to_unlock", "rule_to_unlock"):
            filtered[lock_key] = metadata.pop(lock_key, "")
        if raw_locked is True:
            filtered["locked"] = True
        return
    for container_key in _CONTAINER_ONLY_KEYS:
        metadata.pop(container_key, None)
    if raw_locked is True:
        metadata["locked"] = True


def _normalize_exported_object_metadata(filtered: dict[str, Any]) -> None:
    if not isinstance(filtered.get("metadata_json"), dict):
        return
    metadata = dict(filtered["metadata_json"])
    for stat_key in _STAT_MODIFIER_KEYS:
        if stat_key in metadata and metadata.get(stat_key) == filtered.get(stat_key):
            metadata.pop(stat_key, None)

    item_type = str(filtered.get("item_type") or "").upper()
    hp_change = metadata.pop("hp_change", None)
    stamina_change = metadata.pop("stamina_change", None)
    mana_change = metadata.pop("mana_change", None)
    filtered["hp_change"] = hp_change if hp_change is not None else 0
    filtered["stamina_change"] = stamina_change if stamina_change is not None else 0
    filtered["mana_change"] = mana_change if mana_change is not None else 0

    if item_type == "READABLE":
        filtered["text_log_content"] = metadata.pop("text_log_content", "")
        filtered["text_log_format"] = metadata.pop("text_log_format", "DOCUMENT")
    else:
        metadata.pop("text_log_content", None)
        metadata.pop("text_log_format", None)
        metadata.pop("on_read_script", None)
        metadata.pop("on_read_text", None)

    _export_container_metadata(filtered, metadata, item_type in {"CONTAINER", "CONTAINER_SWITCH"})
    if metadata.pop("quest_item", None) is True:
        filtered["quest_item"] = True

    if item_type == "CONSTRUCTABLE":
        for recipe_key in ("result_item_ids", "kept_ingredients"):
            filtered[recipe_key] = list(metadata.pop(recipe_key, None) or [])
    else:
        metadata.pop("result_item_ids", None)
        metadata.pop("kept_ingredients", None)
        metadata.pop("craft_guard_expression", None)
        metadata.pop("on_craft_success_script", None)
        metadata.pop("on_craft_success_text", None)
        metadata.pop("on_craft_failure_script", None)
        metadata.pop("on_craft_failure_text", None)

    _extract_item_switch_metadata(metadata, filtered, item_type)
    _extract_item_script_metadata(metadata, filtered)

    if metadata:
        filtered["metadata_json"] = metadata
    else:
        filtered.pop("metadata_json", None)


def _normalize_exported_npc_metadata(filtered: dict[str, Any], raw_metadata: Any) -> None:
    if not isinstance(filtered.get("metadata_json"), dict):
        return
    # Extension namespaces are exported as stored: `_prune_none` must not drop their nulls.
    settings, extensions = split_npc_extensions(raw_metadata)
    pruned = filtered["metadata_json"]
    metadata = {key: pruned[key] for key in settings if key in pruned}
    metadata.update(extensions)
    for script_key in (
        "on_defeat_script",
        "on_defeat_text",
        "on_protagonist_enters_scene_script",
        "on_protagonist_enters_scene_text",
        "on_interact_script",
        "on_interact_text",
        "on_receive_item_script",
        "on_receive_item_text",
        "on_recruit_success_script",
        "on_recruit_success_text",
        "on_recruit_failure_script",
        "on_recruit_failure_text",
        "reveal_guard_expression",
    ):
        val = metadata.pop(script_key, None)
        if val:
            filtered[script_key] = val

    if metadata:
        filtered["metadata_json"] = metadata
    else:
        filtered.pop("metadata_json", None)


def _serialize_world_entity(entity: WorldEntity) -> dict[str, Any]:
    """Serialize a world entity with type-specific keys and no None values."""
    raw = {
        c.name: getattr(entity, c.name)
        for c in entity.__table__.columns
        if c.name not in _SYSTEM_ENTITY_KEYS
    }

    entity_type = str(raw.get("entity_type") or "").upper()
    if entity_type == "OBJECT":
        allowed_keys = _ENTITY_BASE_KEYS | _OBJECT_ENTITY_KEYS
    elif entity_type == "NPC":
        allowed_keys = _ENTITY_BASE_KEYS | _NPC_ENTITY_KEYS
    else:
        allowed_keys = set(raw.keys())

    filtered = {
        key: _prune_none(value)
        for key, value in raw.items()
        if key in allowed_keys and value is not None
    }

    if entity_type == "OBJECT":
        _normalize_exported_object_metadata(filtered)
        # Recipes never appear in the world; older adventures may still carry a placeholder.
        if str(filtered.get("item_type") or "").upper() == "CONSTRUCTABLE":
            filtered.pop("image_url", None)
    elif entity_type == "NPC":
        _normalize_exported_npc_metadata(filtered, raw.get("metadata_json"))

    return filtered


def _normalize_loadout_item(item: Any) -> str | None:
    if isinstance(item, dict):
        return item.get("id")
    return item


def _normalize_avatar_loadout(
    avatar: Avatar, entities: list[WorldEntity]
) -> tuple[list[str], dict[str, str]]:
    """Normalize legacy avatar inventory/equipment to ID references for the manifest.

    NOTE: This must NOT mutate the database — exporting is a read-only operation.
    Mutating during export causes "database is locked" errors on SQLite when
    background tasks (e.g. world generation) hold a write lock. We compute
    the cleaned values locally and use them when building the manifest.
    """
    cleaned_inventory = [
        item_id
        for item_id in (_normalize_loadout_item(item) for item in avatar.inventory or [])
        if item_id
    ]
    cleaned_equipment: dict[str, str] = {}
    for slot, item in (avatar.equipment or {}).items():
        item_id = _normalize_loadout_item(item)
        if item_id:
            cleaned_equipment[slot] = item_id

    # Priority deduplication: Scene > Inventory > Equipped
    items_in_scene = {
        ent.id
        for ent in entities
        if ent.entity_type == "OBJECT"
        and ent.current_scene_id
        and ent.current_scene_id != "INVENTORY"
    }

    final_inventory: list[str] = []
    for item_id in cleaned_inventory:
        if item_id in items_in_scene or item_id in final_inventory:
            continue
        final_inventory.append(item_id)

    final_equipment: dict[str, str] = {}
    for slot, item_id in cleaned_equipment.items():
        if item_id in items_in_scene or item_id in final_inventory:
            continue
        if item_id in final_equipment.values():
            continue
        final_equipment[slot] = item_id

    return final_inventory, final_equipment


def _record_to_dict(obj: Any) -> dict[str, Any] | None:
    if not obj:
        return None
    data = {
        c.name: getattr(obj, c.name)
        for c in obj.__table__.columns
        if c.name not in _SYSTEM_ENTITY_KEYS
    }
    if isinstance(obj, WorldScene):
        decor = data.get("decorative_objects")
        if not isinstance(decor, list):
            decor = []
        data["decorative_objects"] = [str(d) for d in decor if isinstance(d, (str, int, float))]
    if isinstance(obj, WorldExit):
        exit_type = str(getattr(obj, "exit_type", "one_way") or "one_way").strip().lower()
        data["exit_type"] = exit_type
        data["is_bidirectional"] = exit_type == "bidirectional"
    return data


def _start_scene_first(scenes: list[WorldScene], start_scene_id: str) -> list[WorldScene]:
    """Start scene first, the rest by id: importers without start_scene_id use the first scene."""
    return sorted(scenes, key=lambda scene: (scene.id != start_scene_id, scene.id))


def _build_adventure_section(adv: AdventureTemplate) -> dict[str, Any]:
    return {
        "origin_id": adv.origin_id,
        "title": adv.title,
        "teaser": adv.teaser,
        "cover_appearance": adv.cover_appearance,
        "version": adv.version,
        "creator": adv.creator,
        "copyright": adv.copyright,
        "license": adv.license,
        "license_url": adv.license_url,
        "language": adv.language,
        "original_prompt": adv.original_prompt,
        "image_url": adv.image_url,
        "rule_enforcement_mode": adv.rule_enforcement_mode,
        "sequence_progression_mode": adv.sequence_progression_mode,
        "dynamic_generation": adv.dynamic_generation,
        "time_per_turn": adv.time_per_turn,
        "pacing_minutes": adv.pacing_minutes,
        "max_time_per_turn": adv.max_time_per_turn,
        "gm_time_control": bool(getattr(adv, "gm_time_control", True)),
        "max_memory_turns": getattr(adv, "max_memory_turns", 10) or 10,
        "clock_enabled": adv.clock_enabled,
        "selected_tone": adv.selected_tone,
        "narrator_voice": adv.narrator_voice,
        "audio_tracks": deepcopy(adv.audio_tracks or []),
        "cutscenes": deepcopy(getattr(adv, "cutscenes", None) or []),
        "intro_cutscene_id": getattr(adv, "intro_cutscene_id", None),
        "win_cutscene_id": getattr(adv, "win_cutscene_id", None),
        "game_over_cutscene_id": getattr(adv, "game_over_cutscene_id", None),
        **export_hero_section(adv, lambda url: url),
        "audio_enabled": bool(getattr(adv, "audio_enabled", True)),
        "fast_travel_enabled": getattr(adv, "fast_travel_enabled", True) is not False,
        "world_map_layout": deepcopy(getattr(adv, "world_map_layout", None)),
        "title_track_id": adv.title_track_id,
        "ui_theme": adv.ui_theme,
        "selected_image_styles": adv.selected_image_styles,
        "generate_scene_images": adv.generate_scene_images,
        "generate_npc_images": adv.generate_npc_images,
        "generate_item_images": adv.generate_item_images,
        "min_scenes": adv.min_scenes,
        "max_scenes": adv.max_scenes,
        "min_items": adv.min_items,
        "max_items": adv.max_items,
        "container_generation_enabled": adv.container_generation_enabled,
        "scripts_generation_enabled": getattr(adv, "scripts_generation_enabled", False),
        "min_containers": adv.min_containers,
        "max_containers": adv.max_containers,
        "text_log_generation_enabled": adv.text_log_generation_enabled,
        "min_text_logs": adv.min_text_logs,
        "max_text_logs": adv.max_text_logs,
        "quest_generation_enabled": adv.quest_generation_enabled,
        "min_quests": adv.min_quests,
        "max_quests": adv.max_quests,
        "award_generation_enabled": adv.award_generation_enabled,
        "min_awards": adv.min_awards,
        "max_awards": adv.max_awards,
        "plot": adv.plot,
        "rules": adv.rules,
        "intro_text": adv.intro_text,
        "completed_condition": adv.completed_condition,
        "gameover_condition": adv.gameover_condition,
        "completed_guard_expression": adv.completed_guard_expression,
        "gameover_guard_expression": adv.gameover_guard_expression,
        "tts_director_notes": adv.tts_director_notes,
        "starting_timestamp": adv.starting_timestamp,
        "is_adventure_generator": adv.is_adventure_generator,
        "time_system": adv.time_system,
        "time_config": adv.time_config,
        "game_over_rules": adv.game_over_rules,
        "npc_conversations": normalize_conversation_settings(adv.npc_conversations),
        "allow_dynamic_items": adv.allow_dynamic_items,
        "can_damage_npcs": adv.can_damage_npcs,
        "npcs_can_damage_protagonist": adv.npcs_can_damage_protagonist,
        "cover_source_adventure_id": adv.cover_source_adventure_id,
        "cover_source_adventure_name": adv.cover_source_adventure_name,
        "cover_similarity_percent": adv.cover_similarity_percent,
        "allow_reuse_source_assets": adv.allow_reuse_source_assets,
    }


def _build_protagonist_section(
    avatar: Avatar | None, inventory: list[str], equipment: dict[str, str]
) -> dict[str, Any]:
    return {
        "name": avatar.name if avatar else "Hero",
        "role": avatar.role if avatar else "Protagonist",
        "description": avatar.description if avatar else "",
        "goal": avatar.goal if avatar else "",
        "character": avatar.character if avatar else "",
        "appearance": avatar.appearance if avatar else None,
        "voice": avatar.voice if avatar else None,
        "profile_image": avatar.profile_image if avatar else None,
        "hp": avatar.hp if avatar else 200,
        "max_hp": avatar.max_hp if avatar else 200,
        "stamina": avatar.stamina if avatar else 200,
        "max_stamina": avatar.max_stamina if avatar else 200,
        "mana": avatar.mana if avatar else 200,
        "max_mana": avatar.max_mana if avatar else 200,
        "exp": avatar.exp if avatar else 0,
        "strength": avatar.strength if avatar else 10,
        "dexterity": avatar.dexterity if avatar else 10,
        "intelligence": avatar.intelligence if avatar else 10,
        "wisdom": avatar.wisdom if avatar else 10,
        "charisma": avatar.charisma if avatar else 10,
        "armor_class": avatar.armor_class if avatar else 10,
        "stats": avatar.stats if avatar else {},
        "status_effects": avatar.status_effects if avatar else [],
        "starting_inventory": list(inventory) if avatar else [],
        "starting_equipment": dict(equipment) if avatar else {},
    }


def _localize_asset_path(path: Any, adventure_dir: str, asset_mapping: dict[str, str]) -> Any:
    """Map a /data/ URL to an assets/ zip path, recording the local file to bundle."""
    if not path or not path.startswith("/data/"):
        return path

    local_full = data_url_to_local_path(path)
    if not local_full:
        logger.warning("Skipping unsafe asset path during ADZ export: %s", path)
        return path

    if os.path.exists(local_full):
        fname = _safe_zip_asset_name(local_full)
        zip_rel = f"assets/{fname}"
        asset_mapping[local_full] = zip_rel
        return zip_rel

    # Fallback: search in adventure_dir if not found directly
    # (handles cases where path might be different but file exists there)
    fname = _safe_zip_asset_name(path)
    for root, _dirs, files in os.walk(adventure_dir):
        if fname in files:
            local_full = _ensure_within_data_dir(os.path.join(root, fname))
            zip_rel = f"assets/{fname}"
            asset_mapping[local_full] = zip_rel
            return zip_rel

    return path


def _localize_manifest_images(
    manifest: dict[str, Any], adventure_dir: str, asset_mapping: dict[str, str]
) -> None:
    adventure = manifest["adventure"]
    adventure["image_url"] = _localize_asset_path(
        adventure.get("image_url"), adventure_dir, asset_mapping
    )
    for tile in (adventure.get("world_map_layout") or {}).get("tiles") or []:
        tile["url"] = _localize_asset_path(tile.get("url"), adventure_dir, asset_mapping)
    adventure["cutscenes"] = localized_cutscenes(
        adventure.get("cutscenes"),
        lambda url: _localize_asset_path(url, adventure_dir, asset_mapping),
    )
    for preset in adventure.get("character_presets") or []:
        preset["profile_image"] = _localize_asset_path(
            preset.get("profile_image"), adventure_dir, asset_mapping
        )
    if manifest["protagonist"]:
        manifest["protagonist"]["profile_image"] = _localize_asset_path(
            manifest["protagonist"].get("profile_image"), adventure_dir, asset_mapping
        )
    for record in [*manifest["scenes"], *manifest["npcs"], *manifest["objects"]]:
        record["image_url"] = _localize_asset_path(
            record.get("image_url"), adventure_dir, asset_mapping
        )
    # The audio library's files travel as assets/ files too.
    for track in adventure.get("audio_tracks") or []:
        if isinstance(track, dict) and track.get("url"):
            track["url"] = _localize_asset_path(track["url"], adventure_dir, asset_mapping)


class AdventureExporter:
    @staticmethod
    async def build_full_manifest(db: AsyncSession, template_id: str) -> dict[str, Any]:
        """
        Gathers all database entities for an adventure and builds a single JSON manifest.
        This follows the standard TaleWeaver .adv format.
        """
        adv = await db.get(AdventureTemplate, template_id)
        if not adv:
            raise ValueError("Adventure not found")
        if not adv.origin_id:
            # Legacy templates get their stable ID on first export so re-exports keep it.
            adv.origin_id = new_origin_id()  # type: ignore[assignment]
            await db.commit()
            await db.refresh(adv)

        # 1. Fetch World State
        scene_res = await db.execute(
            select(WorldScene).where(WorldScene.template_id == template_id)
        )
        start_scene_id = await resolve_initial_scene_id(db, template_id)
        scenes = _start_scene_first(list(scene_res.scalars().all()), start_scene_id)

        exit_res = await db.execute(select(WorldExit).where(WorldExit.template_id == template_id))
        exits = exit_res.scalars().all()

        entity_res = await db.execute(
            select(WorldEntity).where(WorldEntity.template_id == template_id)
        )
        entities = entity_res.scalars().all()

        avatar_res = await db.execute(
            select(Avatar)
            .where(Avatar.template_id == template_id)
            .order_by(Avatar.created_at.asc(), Avatar.id.asc())
            .limit(1)
        )
        avatar = avatar_res.scalars().first()

        inventory, equipment = _normalize_avatar_loadout(avatar, entities) if avatar else ([], {})

        # Build standard manifest structure according to docs/specs/adventure_format.md
        manifest = {
            "format": "TaleWeaver",
            "version": CURRENT_VERSION,
            # Top level for session start, inside "adventure" for the editor and world validation.
            "adventure": {**_build_adventure_section(adv), "start_scene_id": start_scene_id},
            "protagonist": _build_protagonist_section(avatar, inventory, equipment),
            "start_scene_id": start_scene_id,
            # World sections incl. stubs, so an author can continue a campaign from the file.
            "sections": normalize_sections(adv.world_sections),
            "scenes": [_record_to_dict(s) for s in scenes],
            "exits": [_record_to_dict(e) for e in exits],
            "npcs": [_serialize_world_entity(ent) for ent in entities if ent.entity_type == "NPC"],
            "objects": [
                _serialize_world_entity(ent) for ent in entities if ent.entity_type == "OBJECT"
            ],
            "quests": adv.quests or [],
            "awards": adv.awards or [],
            "sequences": adv.sequences or [],
            "scripts": (adv.original_manifest or {}).get("scripts", []),
            "init_script": adv.init_script or "",
            "dynamic_generation": adv.dynamic_generation,
        }
        # Fork-specific data is passed through untouched (docs/specs/adventure_format.md 2.10).
        extensions = manifest_extensions(adv.original_manifest)
        if extensions:
            manifest[EXTENSIONS_KEY] = extensions

        return manifest

    @staticmethod
    async def export_adz(db: AsyncSession, template_id: str) -> bytes:
        """
        Creates an ADZ (Adventure Zip) bundle containing the manifest and all local images.
        """
        manifest = await AdventureExporter.build_full_manifest(db, template_id)

        # Gather local assets
        adventure_dir = _safe_data_path("adventures", "library", template_id)
        if not os.path.exists(adventure_dir):
            # Legacy fallback for pre-migration adventures.
            adventure_dir = _safe_data_path("adventures", template_id)
        asset_mapping: dict[str, str] = {}  # local_path -> zip_path

        _localize_manifest_images(manifest, adventure_dir, asset_mapping)

        # Create the ZIP
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            # 1. Add Manifest
            # Use jsonable_encoder to handle datetime and other non-serializable objects
            encoded_manifest = jsonable_encoder(manifest)
            zip_file.writestr("adventure.adv", json.dumps(encoded_manifest, indent=2))

            # 2. Add Assets
            for local_full, zip_rel in asset_mapping.items():
                if os.path.exists(local_full):
                    safe_local_full = _ensure_within_data_dir(local_full)
                    zip_file.write(safe_local_full, zip_rel)

        return zip_buffer.getvalue()
