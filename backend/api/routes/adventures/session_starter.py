"""Starts a new game session from an adventure template.

The session gets its own avatar, world copy (scenes, exits, entities), visuals and
initial state; the adventure's init script and ``on_init`` triggers run once here.
"""

from __future__ import annotations

import json
from copy import deepcopy
from types import SimpleNamespace
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.session_items import (
    backfill_avatar_items_from_template_entities,
)
from backend.core.config import settings
from backend.core.tts_preferences import TTS_AUTO_SPEAK_KEY, resolve_tts_preferences
from backend.engine.attitudes.core import (
    ATTITUDES_KEY,
    apply_attitude_ops,
    attitudes_enabled,
    seed_attitudes,
)
from backend.engine.audio.audio_state import apply_audio_ops
from backend.engine.characters.hero_choice import UnknownHeroError
from backend.engine.characters.hero_kit import kit_overrides, roster_item_ids
from backend.engine.characters.hero_profile import script_avatar_data
from backend.engine.characters.hero_text import (
    HERO_STATE_KEY,
    fill_hero,
    fill_hero_quests,
    hero_state,
)
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import ghost_sheet, load_roster, sheet_to_session_avatar
from backend.engine.characters.sheet import GHOST_HERO_ID
from backend.engine.conversations.ops import apply_conversation_ops
from backend.engine.conversations.state import CONVERSATIONS_STATE_KEY
from backend.engine.cutscenes.queue import (
    apply_cutscene_ops,
    queue_chapter_cutscene,
    queue_cutscene,
)
from backend.engine.interaction.item_stack_placement import place_item_stacks, start_stack_ledger
from backend.engine.interaction.item_stack_world import settle_item_stacks
from backend.engine.interaction.script_item_apply import add_clone_states, insert_clone_rows
from backend.engine.party.party_ops import apply_party_ops
from backend.engine.party.party_start import seed_starting_party, sync_starting_party_rows
from backend.engine.party.party_state import PARTY_KEY
from backend.engine.rules.exit_access import apply_exit_access_ops
from backend.engine.rules.fast_travel import TRAVEL_KEY, apply_travel_ops, unlock_on_visit
from backend.engine.rules.game_clock import apply_changeset_clock, clock_view
from backend.engine.rules.npc_memory import NPC_MEMORY_STATE_KEY, apply_npc_memory_ops
from backend.engine.rules.npc_pool import NPC_POOL_STATE_KEY, apply_npc_pool_ops
from backend.engine.rules.npc_routines import ROUTINES_STATE_KEY, apply_routine_ops
from backend.engine.rules.pool_npc import session_placement
from backend.engine.rules.respawn import RESPAWN_KEY, apply_respawn_point
from backend.engine.rules.scene_image_variants import apply_scene_image_ops
from backend.engine.scripting.check_proxy import apply_check_ops
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.dialog import store_pending_dialog
from backend.engine.scripting.gm_directions import store_gm_directions
from backend.engine.scripting.narration_skip import store_skip_narration
from backend.engine.scripting.scene_helpers import runner_for_manifest
from backend.engine.sessions.active_sequence import (
    CLEARED_VAR,
    opening_sequence,
    opening_waits_for_guard,
)
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.opening_chapter import (
    has_start_hooks,
    run_opening_hooks,
    start_guarded_opening,
)
from backend.engine.sessions.session_assets import (
    copy_data_asset_to_session,
    ensure_session_dir,
)
from backend.engine.sessions.session_cloning import (
    clone_entity,
    clone_exit,
    clone_scene,
)
from backend.engine.turn.npc_routine_flow import seed_routines
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.base import utc_now
from backend.models.chat import ChatMessage
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from backend.utils.text_utils import generate_session_id

_DEFAULT_MEMORY_TURNS = 10
_LOCK_KEYS = ("code_to_unlock", "item_to_unlock", "rule_to_unlock")
# Start time set by the init script (tw.time.set); moved into SessionState.in_game_time.
_START_MINUTES_KEY = "__init_start_minutes__"
# Copies the init script made; their rows are added with the session's world.
_INIT_CLONES_KEY = "__init_clones__"


async def _template_rows(db: AsyncSession, model: Any, template_id: str) -> list[Any]:
    result = await db.execute(
        select(model).where(model.template_id == template_id, model.session_id.is_(None))
    )
    return list(result.scalars().all())


def _hero_sheet(
    characters: list[dict[str, Any]],
    selection: dict[str, Any],
    hero_id: str,
    library_sheet: Optional[dict[str, Any]],
) -> tuple[dict[str, Any], Optional[dict[str, Any]]]:
    """The sheet the session plays and the kit replacing its items (library heroes only)."""
    if library_sheet:
        return library_sheet, selection["library_kit"]
    if hero_id == GHOST_HERO_ID:
        return ghost_sheet(), None
    character = find_preset(characters, hero_id)
    if character is None:
        raise UnknownHeroError(hero_id)
    return character, None


async def _build_session_avatar(
    db: AsyncSession,
    adventure: AdventureTemplate,
    user: User,
    template_entities: list[WorldEntity],
    hero_id: str,
    hero_sheet: Optional[dict[str, Any]] = None,
) -> tuple[Avatar, dict[str, dict[str, Any]], str]:
    """The session avatar of the chosen hero, the entity overrides of the starting items and
    the hero's teaser (the avatar row has no column for it)."""
    characters, selection = await load_roster(db, adventure)
    sheet, kit = _hero_sheet(characters, selection, hero_id, hero_sheet)
    avatar = sheet_to_session_avatar(sheet, user.id, adventure.id, kit)
    # Heal the portrait on the fly if it points to a deleted session path.
    avatar.profile_image = AdventureLogic.heal_template_avatar_profile_image(
        adventure.id, avatar.profile_image
    )
    chosen = {str(i) for i in avatar.inventory} | {str(i) for i in avatar.equipment.values() if i}
    overrides = kit_overrides(chosen, roster_item_ids(characters, selection), template_entities)
    objects_by_id = {
        ent.id: ent for ent in template_entities if ent.entity_type == "OBJECT" and ent.id
    }
    if objects_by_id:
        backfill_avatar_items_from_template_entities(avatar, objects_by_id)
    db.add(avatar)
    await db.flush()
    return avatar, overrides, str(sheet.get("teaser") or "")


def _initial_lock_state(entity: WorldEntity) -> Optional[dict[str, bool]]:
    if str(getattr(entity, "entity_type", "") or "").upper() != "OBJECT":
        return None
    metadata = dict(getattr(entity, "metadata_json", None) or {})
    if any(metadata.get(key) for key in _LOCK_KEYS):
        return {"locked": True}
    locked = metadata.get("locked")
    return {"locked": locked} if isinstance(locked, bool) else None


def _initial_entity_states(
    adventure: AdventureTemplate,
    asset_snapshot: dict[str, Any],
    template_entities: list[WorldEntity],
) -> dict[str, Any]:
    states: dict[str, Any] = {
        AdventureLogic.SESSION_MANIFEST_SNAPSHOT_KEY: AdventureLogic.build_session_manifest_snapshot(
            adventure
        ),
        "__asset_snapshot__": asset_snapshot,
    }
    for ent in template_entities:
        lock_state = _initial_lock_state(ent)
        if lock_state is not None:
            states[ent.id] = lock_state
    return states


def _init_scripts(adventure: AdventureTemplate) -> tuple[list[Any], Optional[str]]:
    manifest = getattr(adventure, "original_manifest", None) or {}
    scripts = manifest.get("scripts", [])
    init_script = manifest.get("init_script") or getattr(adventure, "init_script", None)
    return scripts, init_script


def _clamp(value: int, change: int, maximum: int) -> int:
    return max(0, min(maximum, value + change))


def _apply_avatar_changes(avatar: Avatar, changes: Any) -> None:
    if changes.player_hp_change:
        avatar.hp = _clamp(avatar.hp, changes.player_hp_change, avatar.max_hp)
    if changes.player_mana_change:
        avatar.mana = _clamp(avatar.mana, changes.player_mana_change, avatar.max_mana)
    if changes.player_stamina_change:
        avatar.stamina = _clamp(avatar.stamina, changes.player_stamina_change, avatar.max_stamina)


def _persist_init_entity_updates(
    entity_states: dict[str, Any],
    changes: Any,
) -> None:
    """Applies entity_updates and entity_movements from init scripts to entity_states."""
    for upd in (
        u
        for u in getattr(changes, "entity_updates", [])
        if isinstance(u, dict) and u.get("entity_id")
    ):
        entity_id = upd["entity_id"]
        entry = dict(entity_states.get(entity_id) or {})
        entry.update({k: v for k, v in upd.items() if k != "entity_id"})
        entity_states[entity_id] = entry
    for move in (
        m
        for m in getattr(changes, "entity_movements", [])
        if isinstance(m, dict) and m.get("entity_id")
    ):
        entity_id = move["entity_id"]
        entry = dict(entity_states.get(entity_id) or {})
        entry["current_scene_id"] = move["to_scene_id"]
        if move.get("to_spatial_position"):
            entry["spatial_position"] = move["to_spatial_position"]
        entity_states[entity_id] = entry


def _run_init_scripts(
    adventure: AdventureTemplate,
    avatar: Avatar,
    first_scene_id: str,
    template_entities: list[WorldEntity],
    entity_states: dict[str, Any],
) -> tuple[list[str], Optional[dict[str, Any]]]:
    """Runs init_script / on_init triggers and the opening chapter's start hooks once.

    Returns the narrative messages for the chat and the chapter the session starts in: the
    opening chapter, or the one the init scripts started or cleared (None).
    """
    scripts, init_script = _init_scripts(adventure)
    has_on_init = any(isinstance(s, dict) and s.get("trigger") == "on_init" for s in scripts)
    opening = opening_sequence(adventure, first_scene_id)
    guarded = opening_waits_for_guard(adventure, first_scene_id)
    if not init_script and not has_on_init and not guarded and not has_start_hooks(opening):
        return [], opening

    init_context = GameContext(
        avatar_data=script_avatar_data(avatar),
        current_scene_id=first_scene_id,
        entities={
            ent.id: {**ent.__dict__, **session_placement(ent)}
            for ent in template_entities
            if ent.id
        },
        exit_states={},
        quests=deepcopy(adventure.quests or []),
        script_vars={},
        in_game_time=0,
        clock=clock_view(SimpleNamespace(in_game_time=0, entity_states={}), adventure),
        audio_library=getattr(adventure, "audio_tracks", None),
        party=entity_states.get(PARTY_KEY),
        respawn=entity_states.get(RESPAWN_KEY),
        travel=entity_states.get(TRAVEL_KEY),
        npc_memory=entity_states.get(NPC_MEMORY_STATE_KEY),
        attitudes=entity_states.get(ATTITUDES_KEY),
        conversations=entity_states.get(CONVERSATIONS_STATE_KEY),
        routines=entity_states.get(ROUTINES_STATE_KEY),
        npc_pool=entity_states.get(NPC_POOL_STATE_KEY),
        story_flags={},
        is_debug_enabled=bool(settings.TALEWEAVER_DEBUG_ENABLED),
        active_sequence_id=str(opening.get("id") or "") if opening else None,
        sequences=getattr(adventure, "sequences", None),
        sequence_progression_mode=getattr(adventure, "sequence_progression_mode", "linear"),
    )
    runner = runner_for_manifest(
        getattr(adventure, "original_manifest", None),
        scripts,
        init_script or "",
        sequences=getattr(adventure, "sequences", None),
    )
    runner.run_init_script(init_context)
    if guarded:
        start_guarded_opening(init_context, adventure, first_scene_id)
    opening, start_texts = run_opening_hooks(runner, init_context)
    changes = init_context.changeset

    entity_states["__script_vars__"] = {**changes.var_updates, "__init_script_executed__": True}
    if opening is None and (changes.sequence_cleared or changes.sequence_completed):
        entity_states["__script_vars__"][CLEARED_VAR] = True
    if getattr(changes, "story_flag_updates", None):
        entity_states["__switch_story_flags__"] = dict(changes.story_flag_updates)
    add_clone_states(entity_states, changes.cloned_entities)
    entity_states[_INIT_CLONES_KEY] = changes.cloned_entities
    apply_npc_pool_ops(entity_states, changes.npc_pool_ops)
    _persist_init_entity_updates(entity_states, changes)
    store_pending_dialog(entity_states, changes.pending_dialog)
    store_gm_directions(entity_states, changes.gm_directions, changes.after_narration)
    apply_audio_ops(entity_states, changes.audio_ops)
    apply_party_ops(entity_states, changes.party_ops)
    apply_respawn_point(entity_states, changes.respawn_point)
    apply_npc_memory_ops(entity_states, changes.npc_memory_ops)
    apply_attitude_ops(entity_states, changes.attitude_ops)
    apply_conversation_ops(entity_states, changes.conversation_ops)
    apply_routine_ops(entity_states, changes.routine_ops)
    apply_exit_access_ops(entity_states, changes.exit_access_ops)
    apply_scene_image_ops(entity_states, changes.scene_image_ops)
    apply_travel_ops(entity_states, changes.travel_ops)
    store_skip_narration(entity_states, changes.skip_narration)
    apply_cutscene_ops(entity_states, changes.cutscene_ops)
    apply_check_ops(entity_states, changes.check_ops)
    # tw.time calls of the init script (start time, pace, pause, timers); see _build_session_state.
    clock_start = SimpleNamespace(in_game_time=0)
    if apply_changeset_clock(clock_start, entity_states, changes.clock_ops):
        entity_states[_START_MINUTES_KEY] = clock_start.in_game_time
    _apply_avatar_changes(avatar, changes)
    ordered = getattr(changes, "ordered_messages", None)
    messages = [str(message) for message in (ordered if ordered else changes.narrative_messages)]
    return messages + start_texts, opening


def _memory_settings(user: User, adventure: AdventureTemplate) -> tuple[int, bool]:
    llm_settings = getattr(user, "llm_settings", None) or {}
    configured_turns = llm_settings.get("turns_before_compacting") or llm_settings.get(
        "default_max_memory_turns"
    )
    adventure_turns = getattr(adventure, "max_memory_turns", None)
    turns = adventure_turns if adventure_turns is not None else configured_turns
    compression = bool(llm_settings.get("enable_history_compression", True))
    return turns or _DEFAULT_MEMORY_TURNS, compression


def _build_session_state(
    adventure: AdventureTemplate,
    session_id: str,
    user: User,
    avatar: Avatar,
    first_scene_id: str,
    entity_states: dict[str, Any],
    opening: Optional[dict[str, Any]],
) -> SessionState:
    memory_turns, compression = _memory_settings(user, adventure)
    active_seq_id = str(opening.get("id") or "") if opening else None
    active_seq_order = int(opening.get("order") or 1) if opening else 0
    # The player's profile defaults decide which voices this session reads aloud.
    entity_states[TTS_AUTO_SPEAK_KEY] = resolve_tts_preferences(user.game_settings)
    # The adventure's intro, then the opening chapter's cut-scene, then those the init scripts
    # queued (each `front` insert goes before the previous ones).
    queue_chapter_cutscene(entity_states, opening, front=True)
    queue_cutscene(entity_states, getattr(adventure, "intro_cutscene_id", None), front=True)

    return SessionState(
        session_id=session_id,
        user_id=user.id,
        template_id=adventure.id,
        avatar_id=avatar.id,
        current_scene_id=first_scene_id,
        in_game_time=int(entity_states.pop(_START_MINUTES_KEY, 0) or 0),
        max_memory_turns=memory_turns,
        enable_history_compression=compression,
        quests=fill_hero_quests(adventure.quests or [], avatar),
        entity_states=entity_states,
        time_system=adventure.time_system or "calendar",
        time_config=deepcopy(adventure.time_config) if adventure.time_config else None,
        start_datetime=AdventureLogic.resolve_start_datetime(
            adventure.original_manifest, time_config=adventure.time_config
        ),
        plot=fill_hero(adventure.plot, avatar),
        rules=fill_hero(adventure.rules, avatar),
        completed_condition=fill_hero(adventure.completed_condition, avatar),
        gameover_condition=fill_hero(adventure.gameover_condition, avatar),
        completed_guard_expression=adventure.completed_guard_expression,
        gameover_guard_expression=adventure.gameover_guard_expression,
        active_sequence_id=active_seq_id,
        active_sequence_order=active_seq_order,
        tts_director_notes=adventure.tts_director_notes,
        selected_image_styles=deepcopy(adventure.selected_image_styles),
        selected_tone=deepcopy(adventure.selected_tone),
    )


async def _add_opening_messages(
    db: AsyncSession,
    session_id: str,
    adventure: AdventureTemplate,
    script_messages: list[str],
    avatar: Avatar,
) -> None:
    license_payload = {
        "creator": adventure.creator,
        "copyright": adventure.copyright,
        "license": adventure.license,
        "license_url": adventure.license_url,
    }
    if any(license_payload.values()):
        # Pin created_at explicitly so the license_info row sorts before the intro text.
        license_msg = ChatMessage(
            session_id=session_id, role="license_info", content=json.dumps(license_payload)
        )
        license_msg.created_at = utc_now()
        db.add(license_msg)
        await db.flush()

    intro_text = fill_hero(adventure.intro_text or "", avatar).strip()
    messages = ([intro_text] if intro_text else []) + script_messages
    for content in messages:
        db.add(ChatMessage(session_id=session_id, role="system", content=content))


def _item_ids(items: Any) -> set[Optional[str]]:
    return {
        item if isinstance(item, str) else (item.get("id") if isinstance(item, dict) else None)
        for item in (items or [])
    }


def _starts_in_inventory(entity: WorldEntity, avatar: Avatar, npc_item_ids: set) -> bool:
    """Keeps ``is_in_inventory`` only for items really held by the avatar or an NPC."""
    if entity.current_scene_id != "INVENTORY":
        return False
    if not avatar.inventory or entity.id in _item_ids(avatar.inventory):
        return bool(entity.is_in_inventory)
    return bool(entity.is_in_inventory) and entity.id in npc_item_ids


async def _clone_template_world(
    db: AsyncSession,
    template_id: str,
    session_id: str,
    avatar: Avatar,
    template_entities: list[WorldEntity],
    entity_images: dict[str, Optional[str]],
    asset_cache: dict[str, str],
    kit_overrides: dict[str, dict[str, Any]],
) -> None:
    for scene in await _template_rows(db, WorldScene, template_id):
        db.add(clone_scene(scene, session_id, asset_cache))

    for exit_row in await _template_rows(db, WorldExit, template_id):
        db.add(clone_exit(exit_row, session_id))

    npc_item_ids = set().union(
        *(_item_ids(e.inventory) for e in template_entities if e.entity_type == "NPC")
    )
    for ent in template_entities:
        image = entity_images.get(ent.id)
        if image is None:
            image = copy_data_asset_to_session(session_id, "entities", ent.image_url, asset_cache)
        db.add(
            clone_entity(
                ent,
                session_id,
                image,
                **{
                    "is_in_inventory": _starts_in_inventory(ent, avatar, npc_item_ids),
                    "unlock_rule": ent.unlock_rule,
                    **kit_overrides.get(ent.id, {}),
                },
            )
        )


def _copy_entity_images(
    session_id: str, template_entities: list[WorldEntity], asset_cache: dict[str, str]
) -> dict[str, Optional[str]]:
    return {
        ent.id: copy_data_asset_to_session(session_id, "entities", ent.image_url, asset_cache)
        or ent.image_url
        for ent in template_entities
        if getattr(ent, "id", None)
    }


async def start_session(
    db: AsyncSession,
    adventure: AdventureTemplate,
    user: User,
    hero_id: str,
    hero_sheet: Optional[dict[str, Any]] = None,
) -> dict:
    """Creates the session rows for ``adventure`` with the hero ``hero_id`` (from
    ``hero_choice.resolve_hero_id``) and returns its identifiers (commits).

    ``hero_sheet`` is the effective sheet of a library hero (``library_hero_flow``)."""
    template_id = adventure.id
    template_entities = await _template_rows(db, WorldEntity, template_id)
    avatar, kit_entity_overrides, hero_teaser = await _build_session_avatar(
        db, adventure, user, template_entities, hero_id, hero_sheet
    )
    first_scene_id = await AdventureLogic.resolve_initial_scene_id(db, template_id)

    new_session = GameSession(
        id=generate_session_id(adventure.title or template_id),
        user_id=user.id,
        avatar_id=avatar.id,
        template_id=template_id,
        adventure_title=adventure.title,
        adventure_image_url=adventure.image_url,
        status="active",
    )
    db.add(new_session)
    await db.flush()
    session_id = new_session.id
    ensure_session_dir(session_id)

    asset_cache: dict[str, str] = {}
    new_session.adventure_image_url = (
        copy_data_asset_to_session(session_id, "cover", adventure.image_url, asset_cache)
        or adventure.image_url
    )
    avatar.profile_image = (
        copy_data_asset_to_session(session_id, "protagonist", avatar.profile_image, asset_cache)
        or avatar.profile_image
    )
    entity_images = _copy_entity_images(session_id, template_entities, asset_cache)
    entity_states = _initial_entity_states(
        adventure,
        {
            "cover": new_session.adventure_image_url,
            "protagonist": avatar.profile_image,
            "entity_images": entity_images,
        },
        template_entities,
    )
    entity_states[HERO_STATE_KEY] = hero_state(hero_id, avatar, hero_teaser)
    seed_starting_party(entity_states, template_entities, first_scene_id)
    if attitudes_enabled(adventure):
        seed_attitudes(entity_states, template_entities)
    # A session that starts at a fast travel point has it unlocked from the start.
    start_scenes = await _template_rows(db, WorldScene, template_id)
    unlock_on_visit(entity_states, next((s for s in start_scenes if s.id == first_scene_id), None))
    script_messages, opening = _run_init_scripts(
        adventure, avatar, first_scene_id, template_entities, entity_states
    )
    init_clones = entity_states.pop(_INIT_CLONES_KEY, [])

    state = _build_session_state(
        adventure, session_id, user, avatar, first_scene_id, entity_states, opening
    )
    seed_routines(state, adventure, template_entities, [str(s.id) for s in start_scenes])
    db.add(state)
    await _add_opening_messages(db, session_id, adventure, script_messages, avatar)
    await _clone_template_world(
        db,
        template_id,
        session_id,
        avatar,
        template_entities,
        entity_images,
        asset_cache,
        kit_entity_overrides,
    )
    await db.flush()
    await insert_clone_rows(db, session_id, init_clones, entity_states)
    await place_item_stacks(db, state, template_entities, {str(s.id) for s in start_scenes})
    await settle_item_stacks(db, state, avatar)
    await start_stack_ledger(db, state, avatar)
    await sync_starting_party_rows(db, session_id, state.entity_states)
    await db.commit()
    return {"game_id": session_id, "template_id": template_id, "avatar_id": avatar.id}
