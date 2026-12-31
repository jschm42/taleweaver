"""Builds the serialisable character-sheet snapshot sent to the game UI."""

from __future__ import annotations

import os
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.narration_styles import DEFAULT_NARRATION_STYLE
from backend.core.tts_preferences import TTS_AUTO_SPEAK_KEY
from backend.core.ui_theme import UI_SKIN_AUTO, normalize_ui_theme
from backend.engine.agent.agent_access import access_fields
from backend.engine.characters.hero_text import HERO_STATE_KEY, hero_teaser
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import load_roster
from backend.engine.characters.sheet import GHOST_HERO_ID
from backend.engine.conversations.settings import chatter_sheet_fields
from backend.engine.interaction.switch_states import has_switch_config
from backend.engine.party.companion_sheet import build_companion_sheet
from backend.engine.rules.game_clock import get_elapsed_ticks
from backend.engine.rules.item_logic import get_item_slot, normalize_equipment_keys
from backend.engine.rules.item_payload import as_int, entity_to_item_dict
from backend.engine.rules.item_resources import effective_resource_view
from backend.engine.rules.quest_items import mark_carried_quest_items
from backend.engine.rules.rest_time import can_rest
from backend.engine.rules.status_effect_presenter import enrich_status_effects_for_ui
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.sessions.asset_url_healing import (
    heal_template_avatar_profile_image,
    resolve_existing_data_asset_url,
)
from backend.engine.sessions.session_adventure import (
    SessionAdventure,
    load_session_adventure,
)
from backend.engine.sessions.session_day_phase import session_day_phase
from backend.engine.sessions.session_start_settings import resolve_start_datetime
from backend.engine.time.adapter import format_ticks
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity, WorldScene
from backend.utils.path_security import data_url_to_local_path

_FALLBACK_CLOCK_START = "2026-04-17T08:00:00"
_STAT_KEYS = ("strength", "dexterity", "intelligence", "wisdom", "charisma", "armor_class")
# Agent flag in the sheet -> (key in entity_states["__agent__"], default).
_AGENT_FLAGS = {
    "agent_active": ("active", False),
    "agent_monkey_mode": ("monkey_mode", False),
    "agent_allow_walkthrough": ("allow_walkthrough", True),
    "agent_step_by_step": ("step_by_step", False),
    "agent_wait_for_tts": ("wait_for_tts", True),
}


class _SheetContext:
    """The session's own adventure copy with a fallback to the raw manifest snapshot."""

    def __init__(
        self,
        adventure: Optional[SessionAdventure],
        snapshot_adventure: dict[str, Any],
        manifest: dict[str, Any],
    ) -> None:
        self.adventure = adventure
        self.snapshot_adventure = snapshot_adventure
        self.manifest = manifest

    def get(self, key: str, default: Any = None) -> Any:
        if self.adventure:
            return getattr(self.adventure, key)
        return self.snapshot_adventure.get(key, default)

    def template_value(self, key: str, default: Any = None) -> Any:
        """Only the session adventure's value (no raw snapshot fallback)."""
        return getattr(self.adventure, key) if self.adventure else default


async def _start_datetime(state: SessionState, ctx: _SheetContext) -> Optional[str]:
    time_config = ctx.get("time_config")
    manifest = ctx.adventure.original_manifest if ctx.adventure else ctx.manifest
    start = resolve_start_datetime(manifest, state=state, time_config=time_config)
    clock_enabled = ctx.template_value("clock_enabled") or ctx.snapshot_adventure.get(
        "clock_enabled"
    )
    if start or not clock_enabled:
        return start
    resolved = resolve_start_datetime({"time_config": time_config or {}}, time_config=time_config)
    return resolved or _FALLBACK_CLOCK_START


def _string_images(images: Any) -> dict[str, str]:
    return {k: v for k, v in (images or {}).items() if isinstance(v, str) and v}


async def _entity_image_map(db: AsyncSession, state: SessionState, snapshot: dict) -> dict:
    snapshot_images = _string_images(snapshot.get("entity_images"))
    if "__asset_snapshot__" in (state.entity_states or {}):
        return snapshot_images
    res = await db.execute(
        select(WorldEntity.id, WorldEntity.image_url).where(
            WorldEntity.session_id == state.session_id, WorldEntity.image_url.is_not(None)
        )
    )
    image_map = {row.id: row.image_url for row in res.all() if row.id}
    image_map.update(snapshot_images)
    return image_map


async def _item_entities(db: AsyncSession, avatar: Avatar, session_id: str) -> dict[str, Any]:
    """Entities for items stored as bare IDs (legacy format); session rows win over template rows."""
    equipment = normalize_equipment_keys(avatar.equipment).values()
    ids = {i for i in [*(avatar.inventory or []), *equipment] if isinstance(i, str) and i}
    if not ids:
        return {}
    lookup: dict[str, Any] = {}
    result = await db.execute(select(WorldEntity).where(WorldEntity.id.in_(ids)))
    for ent in result.scalars().all():
        if ent.id not in lookup or ent.session_id == session_id:
            lookup[ent.id] = ent
    return lookup


def _sheet_item(item: dict, image_map: dict[str, str]) -> dict:
    item_copy = dict(item)
    if not item_copy.get("slot"):
        wearables = item_copy.get("wearable_slots")
        if isinstance(wearables, list) and wearables:
            item_copy["slot"] = wearables[0]
        elif isinstance(wearables, str) and wearables:
            item_copy["slot"] = wearables
        else:
            item_copy["slot"] = get_item_slot(
                item_copy.get("name", ""), item_copy.get("item_type", "PICKABLE")
            )
    if "wearable_slots" not in item_copy and item_copy.get("slot"):
        item_copy["wearable_slots"] = [item_copy["slot"]]
    item_id = item_copy.get("id")
    if item_id in image_map and not item_copy.get("image_url"):
        item_copy["image_url"] = image_map[item_id]
    return item_copy


def _expand(item: Any, entity_lookup: dict[str, Any]) -> Any:
    if not isinstance(item, str):
        return item
    entity = entity_lookup.get(item)
    return entity_to_item_dict(entity) if entity else {"name": item}


def _with_switch_state(item: dict, entity_states: dict) -> dict:
    """Carried and equipped items show live session switch and resource state."""
    resource_view = effective_resource_view(item, entity_states)
    if resource_view is not None:
        item["resource"] = resource_view
    override = entity_states.get(str(item.get("id") or ""))
    if not isinstance(override, dict):
        return item
    if override.get("switch_state"):
        item["switch_state"] = override["switch_state"]
    if not has_switch_config(item):
        return item
    if isinstance(override.get("disabled_switch_states"), list):
        item["disabled_switch_states"] = override["disabled_switch_states"]
    if "switch_status_text" in override:
        item["switch_status_text"] = str(override.get("switch_status_text") or "")
    return item


def _sync_inventory(
    avatar: Avatar, entity_lookup: dict, image_map: dict, entity_states: dict
) -> list[dict]:
    expanded = (_expand(item, entity_lookup) for item in (avatar.inventory or []))
    return [
        _with_switch_state(_sheet_item(item, image_map), entity_states)
        for item in expanded
        if isinstance(item, dict)
    ]


def _sync_equipment(
    avatar: Avatar, entity_lookup: dict, image_map: dict, entity_states: dict | None = None
) -> dict[str, Any]:
    states = entity_states or {}
    synced: dict[str, Any] = {}
    for slot, raw_item in normalize_equipment_keys(avatar.equipment).items():
        item = _expand(raw_item, entity_lookup) if raw_item else raw_item
        synced[slot] = (
            _with_switch_state(_sheet_item(item, image_map), states)
            if isinstance(item, dict) and item
            else item
        )
    return synced


async def _current_scene(db: AsyncSession, state: SessionState) -> Optional[WorldScene]:
    for owner_filter in (
        WorldScene.session_id == state.session_id,
        WorldScene.template_id == state.template_id,
    ):
        res = await db.execute(
            select(WorldScene).where(WorldScene.id == state.current_scene_id, owner_filter)
        )
        scene = res.scalars().first()
        if scene:
            return scene
    return None


async def _hero_portrait(db: AsyncSession, state: SessionState) -> Optional[str]:
    """The portrait of the character the session plays (the preselected one for older
    sessions); ``None`` for the Ghost."""
    hero = (state.entity_states or {}).get(HERO_STATE_KEY)
    hero_id = str(hero.get("id") or "") if isinstance(hero, dict) else ""
    adventure = await db.get(AdventureTemplate, state.template_id) if state.template_id else None
    if hero_id == GHOST_HERO_ID or adventure is None:
        return None
    characters, selection = await load_roster(db, adventure)
    character = find_preset(characters, hero_id or selection["default_hero_id"])
    return resolve_existing_data_asset_url(character["profile_image"]) if character else None


async def _profile_image(
    db: AsyncSession, state: SessionState, session_image: Any
) -> Optional[str]:
    """Session asset, healed library image, then the played character's portrait."""
    image = session_image
    if image and "/adventures/sessions/" in image:
        abs_path = data_url_to_local_path(image)
        if not abs_path or not os.path.isfile(abs_path):
            image = heal_template_avatar_profile_image(state.template_id, image)
    return image or await _hero_portrait(db, state)


def _agent_fields(state: SessionState) -> dict[str, Any]:
    agent = (state.entity_states or {}).get("__agent__", {})
    fields: dict[str, Any] = {
        name: bool(agent.get(key, default)) for name, (key, default) in _AGENT_FLAGS.items()
    }
    fields["agent_personality"] = str(agent.get("personality", "casual"))
    fields["agent_custom_personality"] = str(agent.get("custom_personality", ""))
    fields["agent_step_delay"] = as_int(agent.get("step_delay")) or 0
    fields["agent_dialogue_level"] = str(agent.get("dialogue_level") or "normal")
    fields["agent_instruction"] = str(agent.get("instruction") or "")
    return fields


def _memory_turns(state: SessionState, adventure: Optional[AdventureTemplate]) -> Any:
    turns = getattr(state, "max_memory_turns", None)
    if turns is not None:
        return turns
    return getattr(adventure, "max_memory_turns", 10) if adventure else 10


def _adventure_fields(state: SessionState, ctx: _SheetContext) -> dict[str, Any]:
    return {
        "adventure_title": ctx.template_value("title", "Unknown"),
        "adventure_version": ctx.template_value("version"),
        "creator": ctx.template_value("creator"),
        "copyright": ctx.template_value("copyright"),
        "license": ctx.template_value("license"),
        "license_url": ctx.template_value("license_url"),
        "template_id": state.template_id,
        "rule_enforcement_mode": ctx.get("rule_enforcement_mode", "rpg"),
        "adventure_tone": ctx.get("selected_tone"),
        "ui_theme": normalize_ui_theme(ctx.get("ui_theme")),
        "clock_enabled": bool(ctx.get("clock_enabled", False)),
        "can_rest": can_rest(ctx.adventure, state.entity_states),
        "time_system": state.time_system or ctx.get("time_system", "relative"),
        "time_config": state.time_config or ctx.get("time_config"),
        "time_per_turn": ctx.get("time_per_turn", 5),
        "max_time_per_turn": ctx.get("max_time_per_turn"),
        "max_memory_turns": _memory_turns(state, ctx.adventure),
        "sequence_progression_mode": getattr(ctx.adventure, "sequence_progression_mode", "linear")
        if ctx.adventure
        else "linear",
    }


def _avatar_fields(avatar: Avatar, total_stats: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": avatar.name,
        "role": avatar.role,
        "description": avatar.description,
        "hp": avatar.hp,
        "max_hp": avatar.max_hp,
        "stamina": avatar.stamina,
        "max_stamina": avatar.max_stamina,
        "mana": avatar.mana,
        "max_mana": avatar.max_mana,
        **{key: total_stats.get(key, getattr(avatar, key)) for key in _STAT_KEYS},
        "stats": total_stats,
        "status_effects": avatar.status_effects or [],
        "special_actions": avatar.stats.get("special_actions") or [],
        "unlocked_actions": avatar.stats.get("unlocked_actions") or [],
        "talents": avatar.stats.get("talents") or [],
        "unlocked_talents": avatar.stats.get("unlocked_talents") or [],
        "talent_uses": avatar.stats.get("talent_uses") or {},
        "exp": avatar.exp,
    }


async def build_sheet_snapshot(
    avatar: Avatar,
    state: SessionState,
    db: AsyncSession,
    manifest_snapshot: dict[str, Any],
    session_manifest: dict[str, Any],
    asset_snapshot: dict[str, Any],
    session_profile_image: Optional[str],
) -> dict:
    """Builds a serialisable character-sheet snapshot."""
    from backend.engine.rules.stat_aggregator import calculate_total_stats

    ctx = _SheetContext(
        await load_session_adventure(db, state),
        manifest_snapshot.get("adventure") or {},
        session_manifest,
    )
    image_map = await _entity_image_map(db, state, asset_snapshot)
    entity_lookup = await _item_entities(db, avatar, state.session_id)
    current_scene = await _current_scene(db, state)
    entity_states = dict(state.entity_states or {})
    inventory = _sync_inventory(avatar, entity_lookup, image_map, entity_states)
    await mark_carried_quest_items(db, state.session_id, inventory)
    time_system = state.time_system or ctx.get("time_system", "relative")
    time_config = state.time_config or ctx.get("time_config")
    status_catalog = get_status_catalog(ctx.adventure, state.entity_states)
    elapsed_ticks = get_elapsed_ticks(state)
    avatar_fields = _avatar_fields(
        avatar, calculate_total_stats(avatar, status_catalog=status_catalog)
    )
    avatar_fields["status_effects"] = enrich_status_effects_for_ui(
        avatar.status_effects or [],
        status_catalog,
        elapsed_ticks,
        time_system=time_system,
        time_config=time_config,
    )
    return {
        **avatar_fields,
        "profile_image": await _profile_image(db, state, session_profile_image),
        # Shown on the hero's hover card instead of the description when set.
        "teaser": hero_teaser(state.entity_states),
        "inventory": inventory,
        "equipment": _sync_equipment(avatar, entity_lookup, image_map, entity_states),
        # The hero dialog's switch to the active companion (None without one).
        "companion": await build_companion_sheet(db, state, image_map),
        "in_game_time": state.in_game_time,
        "elapsed_ticks": state.in_game_time,
        "formatted_time": format_ticks(
            state.in_game_time, time_system=time_system, time_config=time_config
        ),
        "day_phase": session_day_phase(state, ctx.adventure),
        "start_datetime": await _start_datetime(state, ctx),
        "current_scene": current_scene.label if current_scene else state.current_scene_id,
        "scene_id": state.current_scene_id,
        **_adventure_fields(state, ctx),
        "enable_history_compression": bool(getattr(state, "enable_history_compression", True)),
        "narration_style": getattr(state, "narration_style", None) or DEFAULT_NARRATION_STYLE,
        "ui_skin": getattr(state, "ui_skin", None) or UI_SKIN_AUTO,
        "silent_protagonist": bool(getattr(state, "silent_protagonist", False)),
        "tts_auto_speak": (state.entity_states or {}).get(TTS_AUTO_SPEAK_KEY),
        "npc_chatter": chatter_sheet_fields(ctx.get("npc_conversations"), state.entity_states),
        "compressed_history": getattr(state, "compressed_history", None),
        **_agent_fields(state),
        **access_fields(ctx.adventure, state),
        "is_debug_enabled": bool(state.is_debug_enabled),
        "debug_mode": bool(settings.TALEWEAVER_DEBUG_ENABLED or state.is_debug_enabled),
    }
