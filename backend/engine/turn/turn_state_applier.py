from __future__ import annotations

import logging
import re
from datetime import datetime, UTC
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.rules.item_stacks import QUANTITY_KEY, stack_quantity
from backend.engine.interaction.exit_access_flow import mark_closed_edges
from backend.engine.interaction.travel_flow import apply_exit_travel
from backend.engine.turn.award_granting import grant_awards
from backend.engine.interaction.container_detach import (
    detach_from_containers,
    load_session_containers,
)
from backend.engine.world.dynamic_scene_flow import (
    _find_session_scene,
    is_unmaterialized_dynamic_scene,
    materialize_dynamic_scene_for_exit,
    materialize_existing_dynamic_scene,
    sync_dynamic_scene_audio,
)
from backend.engine.sessions.entity_state_merge import merge_entity_states
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.quest_completion import (
    announce_completed_quests,
    hard_rule_quest_ids,
    mark_quests_completed,
)
from backend.engine.turn.sequence_hooks import (
    completed_since,
    open_sequence_id,
    run_sequence_transition_hooks,
)
from backend.engine.interaction.map_engine import MapEngine, load_map_exits
from backend.engine.sessions.scene_entry import enter_scene
from backend.engine.turn.npc_memory_flow import apply_npc_memories
from backend.engine.turn.world_memory_flow import apply_world_memories
from backend.engine.party.orders import give_companion_order
from backend.engine.rules.game_clock import apply_gm_time_request, get_elapsed_ticks
from backend.engine.rules.npc_damage import blocks_hp_loss, can_be_damaged
from backend.engine.rules.status_effect_runtime import apply_status_effect, get_status_catalog
from backend.engine.turn.status_effect_flow import apply_status_apply_hooks
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.engine.rules.rule_engine import (
    EntityMovement,
    GameEvent,
    RuleEngine,
    WorldEntityUpdate,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from backend.utils.path_security import ensure_within_data_dir as _ensure_within_data_dir
from backend.utils.path_security import sanitize_path_component as _sanitize_path_component

if TYPE_CHECKING:
    from backend.engine.turn.turn_manager import GameTurnManager

logger = logging.getLogger(__name__)

CHECKPOINT_REASON_SCENE_CHANGE = "SCENE_CHANGE"
CHECKPOINT_REASON_AWARD_GRANTED = "AWARD_GRANTED"


class TurnStateApplier:
    """Applies game event outcomes to the database, session state, entities, inventory, and awards."""

    def __init__(self, manager: GameTurnManager) -> None:
        self.manager = manager

    @property
    def db(self):
        return self.manager.db

    @property
    def game_id(self):
        return self.manager.game_id

    @property
    def user(self):
        return getattr(self.manager, "user", None)

    @property
    def state(self):
        return self.manager.state

    @property
    def avatar(self):
        return self.manager.avatar

    @property
    def adventure(self):
        return getattr(self.manager, "adventure", None)

    def _queue_checkpoint(self, *args, **kwargs):
        return self.manager._queue_checkpoint(*args, **kwargs)

    async def _save_chat_message(self, *args, **kwargs):
        return await self.manager._save_chat_message(*args, **kwargs)

    def _apply_gm_notes_update(self, *args, **kwargs):
        return self.manager._apply_gm_notes_update(*args, **kwargs)

    def _award_combat_victory_xp(self, *args, **kwargs):
        return self.manager._award_combat_victory_xp(*args, **kwargs)

    def _collect_existing_item_ids(self, *args, **kwargs):
        return self.manager._collect_existing_item_ids(*args, **kwargs)

    async def _spawn_scene_item(self, *args, **kwargs):
        return await self.manager._spawn_scene_item(*args, **kwargs)

    async def _apply_adventure_generator_tools(self, *args, **kwargs):
        return await self.manager._apply_adventure_generator_tools(*args, **kwargs)

    def _upsert_entity_update(self, event: GameEvent, entity_id: str, **fields: object) -> None:
        """Insert or merge a WorldEntityUpdate for ``entity_id`` into the event."""
        if not entity_id:
            return
        if event.updated_entities is None:
            event.updated_entities = []
        for up in event.updated_entities:
            if up.entity_id == entity_id:
                for key, value in fields.items():
                    setattr(up, key, value)
                return
        event.updated_entities.append(WorldEntityUpdate(entity_id=entity_id, **fields))  # type: ignore[arg-type]

    def _upsert_entity_movement(self, event: GameEvent, entity_id: str, to_scene_id: str) -> None:
        """Insert or merge an EntityMovement for ``entity_id`` into the event."""
        if not entity_id or not to_scene_id:
            return
        if event.moved_entities is None:
            event.moved_entities = []
        for move in event.moved_entities:
            if move.entity_id == entity_id:
                move.to_scene_id = to_scene_id
                return
        event.moved_entities.append(EntityMovement(entity_id=entity_id, to_scene_id=to_scene_id))

    async def _build_map_payload(self) -> dict:
        """Helper to build the augmented map payload for the frontend."""
        world_map = await AdventureLogic.get_or_create_map(
            self.db, self.state.template_id, session_id=self.state.session_id
        )
        if not world_map:
            return {"nodes": {}, "edges": [], "current_scene_id": None}

        map_dict = MapEngine.to_dict(world_map)
        map_dict["current_scene_id"] = MapEngine._safe_id(self.state.current_scene_id)
        # Heal stale image_url values (e.g. from deleted sessions) in the map nodes
        for node in map_dict.get("nodes", {}).values():
            if isinstance(node, dict) and node.get("image_url"):
                node["image_url"] = AdventureLogic.resolve_existing_data_asset_url(
                    node["image_url"]
                )

        # Augment with adjacent unvisited scenes
        exits = await load_map_exits(self.db, self.state.template_id, self.state.session_id)
        map_dict = MapEngine.augment_map_data(
            map_dict, exits, self.state.current_scene_id, self.state.exit_states
        )
        await mark_closed_edges(self.db, self.state, exits, map_dict)
        from backend.engine.interaction.session_map_sections import attach_map_sections

        return await attach_map_sections(
            self.db,
            map_dict,
            self.state.template_id,
            session_id=self.state.session_id,
            state=self.state,
        )

    async def _build_awards_payload(self, adventure: AdventureTemplate | None) -> list[dict]:
        """Helper to build the awards payload with earned status."""
        if not self.user:
            return []

        adv_id = adventure.id if adventure else (self.state.template_id if self.state else None)
        awards_list = (
            adventure.awards
            if adventure
            else (AdventureLogic.extract_manifest_snapshot(self.state).get("adventure") or {}).get(
                "awards"
            )
        ) or []
        session_id = self.state.session_id if self.state else None

        return AdventureLogic.build_awards_payload(
            user_earned_awards=self.user.earned_awards,
            adventure_awards=awards_list,
            adventure_id=adv_id,
            session_id=session_id,
        )

    async def _evaluate_deterministic_awards(
        self, event: GameEvent, script_context: Any = None
    ) -> list[str]:
        """Evaluates awards configured with deterministic hard rules and grants them if conditions are met."""
        from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator

        if not self.adventure or not self.adventure.awards or not self.user:
            return []

        messages: list[str] = []
        user_awards = list(self.user.earned_awards or [])
        now = datetime.now(UTC).isoformat()
        modified = False

        for aw in self.adventure.awards:
            if not isinstance(aw, dict) or not aw.get("key"):
                continue
            key = aw["key"]
            already_earned = any(
                ea.get("key") == key
                and (
                    ea.get("template_id") == self.adventure.id
                    or ea.get("adventure_id") == self.adventure.id
                )
                for ea in user_awards
            )
            if already_earned or not HardRuleEvaluator.has_hard_rules(aw):
                continue

            is_met, _ = HardRuleEvaluator.evaluate_hard_rules(
                aw,
                self.avatar,
                self.state,
                new_inventory_items=event.new_inventory_items,
                new_scene_id=event.new_scene_id,
                updated_entities=event.updated_entities,
                script_context=script_context,
            )
            if not is_met:
                continue

            user_awards.append(
                {
                    "key": key,
                    "title": aw.get("title") or key,
                    "description": aw.get("description"),
                    "tier": aw.get("tier"),
                    "template_id": self.adventure.id,
                    "adventure_id": self.adventure.id,
                    "adventure_title": self.adventure.title,
                    "session_id": self.state.session_id,
                    "earned_at": now,
                }
            )
            award_title = aw.get("title") or key
            msg = f"Award Achievement: {award_title}"
            await self._save_chat_message("system", msg)
            messages.append(msg)
            modified = True
            logger.info("[Turn %s] Deterministic Award Granted: %s", self.game_id, key)

        if modified:
            self.user.earned_awards = user_awards
            flag_modified(self.user, "earned_awards")
            self._queue_checkpoint(CHECKPOINT_REASON_AWARD_GRANTED)

        return messages

    async def _apply_game_event(self, event: GameEvent) -> list[str]:
        """Applies technical mutations from a GameEvent to the database and session state. Returns messages for the UI."""
        system_messages: list[str] = []
        states = dict(self.state.entity_states or {})
        existing_item_ids = await self._collect_existing_item_ids()

        def _is_consumable(item: Any) -> bool:
            return str(getattr(item, "item_type", "") or "").upper() == "CONSUMABLE"

        def _allocate_copied_item_id(source_id: str | None) -> str:
            base = re.sub(r"[^A-Za-z0-9_\-]", "_", source_id or "CONSUMABLE")[:40] or "CONSUMABLE"
            counter = 1
            candidate = f"{base}_COPY_{counter}"
            while candidate in existing_item_ids:
                counter += 1
                candidate = f"{base}_COPY_{counter}"
            return candidate

        # If we are removing items in this event, they don't count as "existing" for duplicate checks
        # if the LLM wants to replace them with an updated version using the same ID.
        if event.removed_inventory_item_ids:
            logger.info(
                "[Turn %s] Removing from duplicate check: %s",
                self.game_id,
                event.removed_inventory_item_ids,
            )
            existing_item_ids -= set(event.removed_inventory_item_ids)

        logger.info(
            "[Turn %s] Existing inventory IDs after removals: %s",
            self.game_id,
            list(existing_item_ids),
        )

        if event.new_inventory_items:
            filtered_inventory_items = []
            for item in event.new_inventory_items:
                match = (
                    next(
                        (
                            i
                            for i in (self.avatar.inventory or [])
                            if isinstance(i, dict) and i.get("id") == item.id
                        ),
                        None,
                    )
                    if item.id
                    else None
                )

                if item.id and item.id in existing_item_ids and _is_consumable(item):
                    if not item.image_url and isinstance(match, dict) and match.get("image_url"):
                        item.image_url = match.get("image_url")
                    source_id = item.id
                    item.id = _allocate_copied_item_id(source_id)
                    logger.info(
                        "[Turn %s] Cloning duplicate consumable %s as %s",
                        self.game_id,
                        source_id,
                        item.id,
                    )

                if not item.image_url:
                    try:
                        from backend.engine.media.media_engine import MediaEngine
                        from backend.core.config import settings
                        import os
                        import uuid

                        item_type = item.item_type or "PICKABLE"
                        safe_id = re.sub(
                            r"[^A-Za-z0-9_\-]", "_", item.id or f"LOOT_{uuid.uuid4().hex[:8]}"
                        )[:50]
                        safe_adventure_id = (
                            _sanitize_path_component(self.adventure.id) or "adventure"
                        )
                        target_dir = _ensure_within_data_dir(
                            os.path.join(
                                settings.DATA_DIR,
                                "adventures",
                                "library",
                                safe_adventure_id,
                                "entities",
                            )
                        )
                        item.image_url = await MediaEngine.generate_placeholder(
                            adventure_id=self.adventure.id,
                            entity_id=safe_id,
                            target_dir=target_dir,
                            category=f"ITEM_{item_type.upper()}",
                        )
                    except Exception as e:
                        logger.error("Failed to generate new inventory item placeholder: %s", e)

                if item.id and item.id in existing_item_ids:
                    # Check if it's a true duplicate (same name)
                    if match:
                        if match.get("name") == item.name:
                            logger.info(
                                "[Turn %s] Skipping true duplicate inventory item id: %s",
                                self.game_id,
                                item.id,
                            )
                            continue
                        else:
                            logger.info(
                                "[Turn %s] Permitting implied update for item id %s (Name: %s -> %s)",
                                self.game_id,
                                item.id,
                                match.get("name"),
                                item.name,
                            )
                    else:
                        logger.info(
                            "[Turn %s] Permitting pickup/implied update for item id %s (exists in session but not in inventory)",
                            self.game_id,
                            item.id,
                        )

                filtered_inventory_items.append(item)
                if item.id:
                    existing_item_ids.add(item.id)
            event.new_inventory_items = filtered_inventory_items

        if event.spawned_items:
            filtered_spawned_items = []
            for item in event.spawned_items:
                match = (
                    next(
                        (
                            i
                            for i in (self.avatar.inventory or [])
                            if isinstance(i, dict) and i.get("id") == item.id
                        ),
                        None,
                    )
                    if item.id
                    else None
                )
                # Allow if it's a replacement for an item being removed
                is_replacement = (
                    event.removed_inventory_item_ids and item.id in event.removed_inventory_item_ids
                )
                if (
                    item.id
                    and item.id in existing_item_ids
                    and not is_replacement
                    and _is_consumable(item)
                ):
                    if not item.image_url and isinstance(match, dict) and match.get("image_url"):
                        item.image_url = match.get("image_url")
                    source_id = item.id
                    item.id = _allocate_copied_item_id(source_id)
                    logger.info(
                        "[Turn %s] Cloning duplicate spawned consumable %s as %s",
                        self.game_id,
                        source_id,
                        item.id,
                    )

                if (
                    item.id
                    and item.id in existing_item_ids
                    and not is_replacement
                    and match
                    and match.get("name") == item.name
                ):
                    logger.info(
                        "[Turn %s] Skipping true duplicate spawned item id: %s",
                        self.game_id,
                        item.id,
                    )
                    continue

                filtered_spawned_items.append(item)
                if item.id:
                    existing_item_ids.add(item.id)
            event.spawned_items = filtered_spawned_items

        if event.new_status_effects:
            for effect in event.new_status_effects:
                msg = f"You are now: {effect}"
                await self._save_chat_message("system", msg)
                system_messages.append(msg)

        elapsed_ticks = get_elapsed_ticks(self.state)
        status_catalog = get_status_catalog(
            self.adventure, getattr(self.state, "entity_states", None)
        )
        old_hp = self.avatar.hp
        old_status = list(self.avatar.status_effects or [])
        new_effects = list(event.new_status_effects or [])
        event_without_status = event.model_copy(update={"new_status_effects": []})
        RuleEngine.apply_event(
            self.avatar,
            event_without_status,
            status_catalog=status_catalog,
            elapsed_ticks=elapsed_ticks,
        )
        applied_infos: list[dict[str, Any]] = []
        if new_effects:
            updated_effects = list(self.avatar.status_effects or [])
            for eff in new_effects:
                updated_effects, info = apply_status_effect(
                    updated_effects,
                    eff,
                    catalog=status_catalog,
                    elapsed_ticks=elapsed_ticks,
                    source_id="gm_event",
                )
                applied_infos.append(info)
            self.avatar.status_effects = updated_effects
            if hasattr(self.avatar, "_sa_instance_state"):
                flag_modified(self.avatar, "status_effects")
        if applied_infos:
            apply_msgs = await apply_status_apply_hooks(self.manager, self.avatar, applied_infos)
            for msg in apply_msgs:
                system_messages.append(str(msg))
        prot_meta = getattr(self.avatar, "stats", None) or {}
        if self.avatar.hp != old_hp:
            if prot_meta.get("on_hp_change_script"):
                msgs = await self.manager._execute_inline_script(
                    prot_meta["on_hp_change_script"], "on_hp_change", "protagonist"
                )
                system_messages.extend(msgs)
            if prot_meta.get("on_hp_change_text"):
                await self._save_chat_message("system", prot_meta["on_hp_change_text"])
                system_messages.append(prot_meta["on_hp_change_text"])
        if list(self.avatar.status_effects or []) != old_status:
            if prot_meta.get("on_status_change_script"):
                msgs = await self.manager._execute_inline_script(
                    prot_meta["on_status_change_script"], "on_status_change", "protagonist"
                )
                system_messages.extend(msgs)
            if prot_meta.get("on_status_change_text"):
                await self._save_chat_message("system", prot_meta["on_status_change_text"])
                system_messages.append(prot_meta["on_status_change_text"])

        if event.new_scene_id and getattr(self.manager, "arrival_narration", False) is True:
            # Narrating an arrival through an exit or the opening prologue: the player did not ask to move on.
            logger.info(
                "[Turn %s] Ignored GM scene change to '%s' during arrival/opening narration",
                self.game_id,
                event.new_scene_id,
            )
            event.new_scene_id = None
            event.scene_label = None
            event.exit_label = None

        # Before a scene change: the character the protagonist leaves still remembers it.
        await apply_npc_memories(self.manager, event)

        # Before a scene change, so "wait here" in the same message leaves the companion behind.
        if event.companion_order and not getattr(self.manager, "arrival_narration", False):
            order = await give_companion_order(self.db, self.state, event.companion_order)
            logger.info("[Turn %s] Companion order: %s", self.game_id, order.message)
            if order.applied:
                await self._save_chat_message("system", order.message)
                system_messages.append(order.message)

        state_dirty = False
        if event.new_scene_id and event.new_scene_id != self.state.current_scene_id:
            # Enforce that the target scene is adjacent (connected by a WorldExit from the current scene)
            exit_res = await self.db.execute(
                select(WorldExit).where(
                    WorldExit.session_id == self.state.session_id,
                    or_(
                        and_(
                            WorldExit.from_scene_id == self.state.current_scene_id,
                            WorldExit.to_scene_id == event.new_scene_id,
                        ),
                        and_(
                            WorldExit.from_scene_id == event.new_scene_id,
                            WorldExit.to_scene_id == self.state.current_scene_id,
                            WorldExit.exit_type == "bidirectional",
                        ),
                    ),
                )
            )
            valid_exit = exit_res.scalars().first()
            if not valid_exit:
                blocked_msg = f"Movement blocked: The destination '{event.new_scene_id}' is not adjacent to your current location."
                await self._save_chat_message("system", blocked_msg)
                system_messages.append(blocked_msg)

                logger.warning(
                    f"[Turn {self.game_id}] Blocked invalid/non-adjacent scene transition: "
                    f"{self.state.current_scene_id} -> {event.new_scene_id}"
                )
                event.new_scene_id = None
                event.scene_label = None
                event.exit_label = None
                event.new_world_memories = None
            else:
                old_scene_id = self.state.current_scene_id
                old_sc_db = None
                if old_scene_id:
                    old_sc_res = await self.db.execute(
                        select(WorldScene).where(
                            WorldScene.id == old_scene_id,
                            WorldScene.session_id == self.state.session_id,
                        )
                    )
                    old_sc_db = old_sc_res.scalars().first()
                    if old_sc_db:
                        if old_sc_db.on_leave_scene_script:
                            msgs = await self.manager._execute_inline_script(
                                old_sc_db.on_leave_scene_script, "on_leave_scene", old_sc_db.id
                            )
                            system_messages.extend(msgs)
                        if old_sc_db.on_leave_scene_text:
                            await self._save_chat_message("system", old_sc_db.on_leave_scene_text)
                            system_messages.append(old_sc_db.on_leave_scene_text)

                target_sc_db = await _find_session_scene(
                    self.db, self.state.session_id, event.new_scene_id
                )
                if valid_exit and (
                    getattr(valid_exit, "dynamic_zone", None)
                    or is_unmaterialized_dynamic_scene(self.state, target_sc_db)
                ):
                    await materialize_dynamic_scene_for_exit(
                        db=self.db,
                        state=self.state,
                        adventure=self.manager.adventure,
                        user=self.manager.user,
                        world_exit=valid_exit,
                        origin_scene=old_sc_db,
                        language=self.manager.adventure.language or "English",
                        pending_visuals=getattr(self.manager, "pending_dynamic_visuals", None),
                    )
                elif target_sc_db and is_unmaterialized_dynamic_scene(self.state, target_sc_db):
                    await materialize_existing_dynamic_scene(
                        db=self.db,
                        state=self.state,
                        adventure=self.manager.adventure,
                        user=self.manager.user,
                        target_scene=target_sc_db,
                        origin_scene=old_sc_db,
                        exit_label=getattr(valid_exit, "label", None)
                        or event.exit_label
                        or "Passage",
                        language=self.manager.adventure.language or "English",
                        pending_visuals=getattr(self.manager, "pending_dynamic_visuals", None),
                    )

                self.state.current_scene_id = event.new_scene_id
                sync_dynamic_scene_audio(self.state, event.new_scene_id)
                state_dirty = True
                for msg in await enter_scene(
                    self.db,
                    self.state,
                    old_scene_id,
                    world_exit=valid_exit,
                    adventure=self.adventure,
                ):
                    await self._save_chat_message("system", msg)
                    system_messages.append(msg)
                for msg in apply_exit_travel(self.manager, valid_exit):
                    await self._save_chat_message("system", msg)
                    system_messages.append(msg)

                # Map Update
                try:
                    world_map = await AdventureLogic.get_or_create_map(
                        self.db, self.state.template_id, session_id=self.state.session_id
                    )
                    # 1. Register exit between scenes
                    MapEngine.register_exit(
                        world_map,
                        old_scene_id,
                        event.new_scene_id,
                        exit_label=event.exit_label or "",
                        exit_type=valid_exit.exit_type if valid_exit else "one_way",
                    )
                    # 2. Register visit to the new scene
                    # Use session snapshot for scene data
                    scene_res = await self.db.execute(
                        select(WorldScene).where(
                            WorldScene.id == event.new_scene_id,
                            WorldScene.session_id == self.state.session_id,
                        )
                    )
                    new_scene_db = scene_res.scalars().first()

                    # Add system message for scene change
                    scene_name = (
                        new_scene_db.label
                        if new_scene_db
                        else (event.scene_label or "a new location")
                    )
                    msg = f"You have entered: {scene_name}"
                    await self._save_chat_message("system", msg)
                    system_messages.append(msg)
                    self._queue_checkpoint(CHECKPOINT_REASON_SCENE_CHANGE, scene_label=scene_name)

                    # Trigger on_open_exit and on_exit_used if applicable
                    if valid_exit:
                        if valid_exit.on_open_exit_script:
                            msgs = await self.manager._execute_inline_script(
                                valid_exit.on_open_exit_script, "on_open_exit", valid_exit.id
                            )
                            system_messages.extend(msgs)
                        if valid_exit.on_open_exit_text:
                            await self._save_chat_message("system", valid_exit.on_open_exit_text)
                            system_messages.append(valid_exit.on_open_exit_text)
                        if getattr(valid_exit, "on_exit_used_script", None):
                            msgs = await self.manager._execute_inline_script(
                                valid_exit.on_exit_used_script, "on_exit_used", valid_exit.id
                            )
                            system_messages.extend(msgs)
                        if getattr(valid_exit, "on_exit_used_text", None):
                            await self._save_chat_message("system", valid_exit.on_exit_used_text)
                            system_messages.append(valid_exit.on_exit_used_text)

                    if new_scene_db and new_scene_db.on_enter_scene_script:
                        msgs = await self.manager._execute_inline_script(
                            new_scene_db.on_enter_scene_script, "on_enter_scene", new_scene_db.id
                        )
                        system_messages.extend(msgs)
                    if new_scene_db and new_scene_db.on_enter_scene_text:
                        await self._save_chat_message("system", new_scene_db.on_enter_scene_text)
                        system_messages.append(new_scene_db.on_enter_scene_text)

                    # Check for NPCs in the new scene and run their hooks
                    npc_res = await self.db.execute(
                        select(WorldEntity).where(
                            WorldEntity.session_id == self.game_id, WorldEntity.entity_type == "NPC"
                        )
                    )
                    all_npcs = npc_res.scalars().all()
                    for npc in all_npcs:
                        npc_scene = states.get(npc.id, {}).get(
                            "current_scene_id", npc.current_scene_id
                        )
                        if npc_scene == event.new_scene_id:
                            npc_meta = dict(npc.metadata_json or {})
                            if npc_meta.get("on_protagonist_enters_scene_script"):
                                msgs = await self.manager._execute_inline_script(
                                    npc_meta["on_protagonist_enters_scene_script"],
                                    "on_protagonist_enters_scene",
                                    npc.id,
                                )
                                system_messages.extend(msgs)
                            if npc_meta.get("on_protagonist_enters_scene_text"):
                                await self._save_chat_message(
                                    "system", npc_meta["on_protagonist_enters_scene_text"]
                                )
                                system_messages.append(npc_meta["on_protagonist_enters_scene_text"])

                            attack_mode = npc_meta.get("attack_mode", "PASSIVE")
                            if attack_mode == "ATTACK_ON_SIGHT":
                                msg = f"{npc.name} is hostile and attacks on sight!"
                                await self._save_chat_message("system", msg)
                                system_messages.append(msg)

                    MapEngine.register_visit(
                        world_map,
                        event.new_scene_id,
                        label=new_scene_db.label if new_scene_db else event.scene_label,
                        description=new_scene_db.description if new_scene_db else None,
                        image_url=new_scene_db.image_url if new_scene_db else None,
                    )
                except Exception as e:
                    logger.error(f"Map update failed during turn: {e}")

        # Entity State Overrides (Movement, Stats, Visibility)
        base_states = self.state.entity_states or {}
        states = dict(base_states)

        if event.moved_entities:
            for move in event.moved_entities:
                eid = move.entity_id
                if eid not in states:
                    states[eid] = {}
                if move.to_scene_id:
                    states[eid]["current_scene_id"] = move.to_scene_id
                    # If moving to a new scene, clear spatial position unless a new one is provided
                    if not move.to_spatial_position:
                        states[eid]["spatial_position"] = None

                    # Emit system message for NPC movement
                    ent_name = eid
                    ent_res = await self.db.execute(
                        select(WorldEntity).where(
                            WorldEntity.id == eid, WorldEntity.session_id == self.game_id
                        )
                    )
                    ent_obj = ent_res.scalars().first()
                    if ent_obj:
                        ent_name = ent_obj.name
                    scene_label = move.to_scene_id
                    scene_res = await self.db.execute(
                        select(WorldScene).where(
                            WorldScene.id == move.to_scene_id, WorldScene.session_id == self.game_id
                        )
                    )
                    scene_obj = scene_res.scalars().first()
                    if scene_obj:
                        scene_label = scene_obj.label
                    msg = f"{ent_name} moved to {scene_label}."
                    await self._save_chat_message("system", msg)
                    system_messages.append(msg)

                if move.to_spatial_position:
                    states[eid]["spatial_position"] = move.to_spatial_position
                state_dirty = True

        if event.updated_entities:
            session_ents_res = await self.db.execute(
                select(WorldEntity).where(WorldEntity.session_id == self.game_id)
            )
            canonical_ents = session_ents_res.scalars().all()
            ent_lookup_by_id = {e.id.upper(): e.id for e in canonical_ents if e.id}
            ent_rows = {e.id: e for e in canonical_ents if e.id}
            ent_lookup_by_name = {
                (e.name or "").strip().lower(): e.id for e in canonical_ents if e.name
            }

            for update in event.updated_entities:
                raw_eid = str(update.entity_id or "").strip()
                canonical_id = (
                    ent_lookup_by_id.get(raw_eid.upper())
                    or ent_lookup_by_name.get(raw_eid.lower())
                    or raw_eid
                )
                eid = canonical_id
                ent_obj = None
                if eid not in states:
                    states[eid] = {}
                if update.name is not None:
                    states[eid]["name"] = update.name
                if update.description is not None:
                    states[eid]["description"] = update.description
                if update.spatial_position is not None:
                    states[eid]["spatial_position"] = update.spatial_position
                if update.is_hidden is not None:
                    states[eid]["is_hidden"] = update.is_hidden
                if update.hp is not None and not blocks_hp_loss(
                    self.state.entity_states.get(eid), ent_rows.get(eid), update.hp
                ):
                    states[eid]["hp"] = update.hp
                if update.mana is not None:
                    states[eid]["mana"] = update.mana
                if update.stamina is not None:
                    states[eid]["stamina"] = update.stamina
                if update.is_attackable is not None:
                    states[eid]["is_attackable"] = update.is_attackable
                if update.is_killable is not None:
                    states[eid]["is_killable"] = update.is_killable
                if update.switch_state is not None:
                    states[eid]["switch_state"] = update.switch_state
                if update.notes is not None:
                    states[eid]["notes"] = update.notes
                if update.moveable is not None:
                    states[eid]["moveable"] = update.moveable
                if update.allowed_scenes is not None:
                    states[eid]["allowed_scenes"] = update.allowed_scenes
                if update.is_defeated is True and not can_be_damaged(
                    self.state.entity_states.get(eid), ent_rows.get(eid)
                ):
                    # "NPC can be damaged" is off: the GM cannot defeat this NPC either.
                    update.is_defeated = None
                if update.is_defeated is not None:
                    was_defeated = self.state.entity_states.get(eid, {}).get("is_defeated", False)
                    if not was_defeated and update.is_defeated is True:
                        ent_res = await self.db.execute(
                            select(WorldEntity).where(
                                WorldEntity.id == eid,
                                WorldEntity.session_id == self.game_id,
                            )
                        )
                        ent_obj = ent_res.scalars().first()
                        if ent_obj and ent_obj.entity_type == "NPC":
                            xp_gained = self._award_combat_victory_xp(ent_obj)
                            msg = f"Defeated {ent_obj.name}!"
                            xp_msg = f"you gained {xp_gained} XP"
                            await self._save_chat_message("system", msg)
                            await self._save_chat_message("system", xp_msg)
                            system_messages.append(msg)
                            system_messages.append(xp_msg)

                            npc_meta = dict(ent_obj.metadata_json or {})
                            if npc_meta.get("on_defeat_script"):
                                msgs = await self.manager._execute_inline_script(
                                    npc_meta["on_defeat_script"], "on_defeat", ent_obj.id
                                )
                                system_messages.extend(msgs)
                            if npc_meta.get("on_defeat_text"):
                                await self._save_chat_message("system", npc_meta["on_defeat_text"])
                                system_messages.append(npc_meta["on_defeat_text"])
                    states[eid]["is_defeated"] = update.is_defeated
                if update.locked is not None:
                    was_locked = self.state.entity_states.get(eid, {}).get("locked")
                    if was_locked is None:
                        ent_res = await self.db.execute(
                            select(WorldEntity).where(
                                WorldEntity.id == eid,
                                WorldEntity.session_id == self.game_id,
                            )
                        )
                        ent_obj = ent_res.scalars().first()
                        if ent_obj:
                            metadata_json = dict(ent_obj.metadata_json or {})
                            was_locked = bool(
                                metadata_json.get("locked")
                                or metadata_json.get("code_to_unlock")
                                or metadata_json.get("item_to_unlock")
                                or metadata_json.get("rule_to_unlock")
                            )

                    if was_locked and update.locked is False:
                        if ent_obj is None:
                            ent_res = await self.db.execute(
                                select(WorldEntity).where(
                                    WorldEntity.id == eid,
                                    WorldEntity.session_id == self.game_id,
                                )
                            )
                            ent_obj = ent_res.scalars().first()

                        if (
                            ent_obj
                            and ent_obj.entity_type == "OBJECT"
                            and str(ent_obj.item_type or "").upper()
                            in {"CONTAINER", "CONTAINER_SWITCH"}
                        ):
                            metadata_json = dict(ent_obj.metadata_json or {})
                            code_to_unlock = str(metadata_json.get("code_to_unlock") or "").strip()
                            if code_to_unlock:
                                xp_reward = (
                                    metadata_json.get("exp_reward")
                                    or metadata_json.get("xp_reward")
                                    or 100
                                )
                                self.avatar.exp = (self.avatar.exp or 0) + xp_reward
                                msg = f"Unlocked {ent_obj.name} with the correct code!"
                                xp_msg = f"you gained {xp_reward} XP"
                                await self._save_chat_message("system", msg)
                                await self._save_chat_message("system", xp_msg)
                                system_messages.append(msg)
                                system_messages.append(xp_msg)
                            else:
                                msg = f"Container unlocked: {ent_obj.name}."
                                await self._save_chat_message("system", msg)
                                system_messages.append(msg)

                            if metadata_json.get("on_unlock_success_script"):
                                msgs = await self.manager._execute_inline_script(
                                    metadata_json["on_unlock_success_script"],
                                    "on_unlock_success",
                                    ent_obj.id,
                                )
                                system_messages.extend(msgs)
                            if metadata_json.get("on_unlock_success_text"):
                                await self._save_chat_message(
                                    "system", metadata_json["on_unlock_success_text"]
                                )
                                system_messages.append(metadata_json["on_unlock_success_text"])
                    states[eid]["locked"] = update.locked
                if update.inventory is not None:
                    states[eid]["inventory"] = [
                        i.model_dump(exclude_none=True) for i in update.inventory
                    ]
                state_dirty = True

        if event.deleted_entities:
            for eid in event.deleted_entities:
                if eid not in states:
                    states[eid] = {}
                states[eid]["is_hidden"] = True
                state_dirty = True

        if event.new_inventory_items:
            for item in event.new_inventory_items:
                if item.id:
                    if item.id not in states:
                        states[item.id] = {}
                    states[item.id]["is_in_inventory"] = True
                    state_dirty = True

                    item_id_str = item.id.strip() if item.id else ""
                    item_name_str = (item.name or "").strip()
                    name_clauses = [func.upper(WorldEntity.name) == item_id_str.upper()]
                    if item_name_str:
                        name_clauses.append(func.upper(WorldEntity.name) == item_name_str.upper())

                    ent_res = await self.db.execute(
                        select(WorldEntity)
                        .where(
                            or_(func.upper(WorldEntity.id) == item_id_str.upper(), *name_clauses),
                            or_(
                                WorldEntity.session_id == self.game_id,
                                and_(
                                    WorldEntity.template_id == self.adventure.id,
                                    WorldEntity.session_id.is_(None),
                                ),
                            ),
                        )
                        .order_by(WorldEntity.session_id.desc().nulls_last())
                    )
                    ent_obj = ent_res.scalars().first()
                    if ent_obj:
                        meta = dict(ent_obj.metadata_json or {})
                        if meta.get("on_pickup_script"):
                            msgs = await self.manager._execute_inline_script(
                                meta["on_pickup_script"], "on_pickup", ent_obj.id
                            )
                            system_messages.extend(msgs)
                        if meta.get("on_pickup_text"):
                            await self._save_chat_message("system", meta["on_pickup_text"])
                            system_messages.append(meta["on_pickup_text"])

        granted_ids = [item.id for item in event.new_inventory_items or [] if item.id]
        if granted_ids:
            containers = await load_session_containers(self.db, self.game_id)
            if detach_from_containers(states, containers, granted_ids):
                state_dirty = True

        if event.removed_inventory_item_ids:
            for item_id in event.removed_inventory_item_ids:
                if item_id:
                    item_id_str = item_id.strip()
                    ent_res = await self.db.execute(
                        select(WorldEntity)
                        .where(
                            or_(
                                func.upper(WorldEntity.id) == item_id_str.upper(),
                                func.upper(WorldEntity.name) == item_id_str.upper(),
                            ),
                            or_(
                                WorldEntity.session_id == self.game_id,
                                and_(
                                    WorldEntity.template_id == self.adventure.id,
                                    WorldEntity.session_id.is_(None),
                                ),
                            ),
                        )
                        .order_by(WorldEntity.session_id.desc().nulls_last())
                    )
                    ent_obj = ent_res.scalars().first()
                    if ent_obj:
                        meta = dict(ent_obj.metadata_json or {})
                        if meta.get("on_drop_script"):
                            msgs = await self.manager._execute_inline_script(
                                meta["on_drop_script"], "on_drop", item_id
                            )
                            system_messages.extend(msgs)
                        if meta.get("on_drop_text"):
                            await self._save_chat_message("system", meta["on_drop_text"])
                            system_messages.append(meta["on_drop_text"])

        for item_id, amount in (event.used_stacks or {}).items():
            pile_state = states.get(item_id) or {}
            pile = next(i for i in self.avatar.inventory if i.get("id") == item_id)
            left = stack_quantity(pile, states) - amount
            states[item_id] = {**pile_state, QUANTITY_KEY: max(0, left)}
            state_dirty = True

        if event.spawned_items:
            for item in event.spawned_items:
                await self._spawn_scene_item(item.model_dump(exclude_none=True))
            state_dirty = True

        if event.remember_notes or event.forget_notes or event.clear_notes:
            self._apply_gm_notes_update(
                event.remember_notes, event.forget_notes, bool(event.clear_notes)
            )

        # Quest Updates
        newly_completed_quests = mark_quests_completed(
            self.state, list(event.completed_quest_ids or [])
        )
        if newly_completed_quests:
            state_dirty = True

        if event.earned_award_keys:
            system_messages.extend(await grant_awards(self, event.earned_award_keys))

        script_context = None
        if hasattr(self, "manager") and hasattr(self.manager, "_build_script_context"):
            try:
                script_context = await self.manager._build_script_context()
            except Exception as exc:
                logger.warning("Could not build script context for progression evaluation: %s", exc)

        # Deterministic Award Evaluation for awards configured with hard rules
        det_award_msgs = await self._evaluate_deterministic_awards(event, script_context)
        system_messages.extend(det_award_msgs)

        # Deterministic Quest Sync (Post-LLM check)
        det_completed = mark_quests_completed(
            self.state,
            hard_rule_quest_ids(self.avatar, self.state, script_context, event),
            game_id=self.game_id,
        )
        if det_completed:
            state_dirty = True
            newly_completed_quests.extend(det_completed)

        # One system entry per newly completed quest so players get explicit feedback.
        system_messages.extend(announce_completed_quests(self, newly_completed_quests))

        # Sequence Completion Logic
        open_seq_id = open_sequence_id(self.state)
        seq_messages = AdventureLogic.evaluate_sequence_progress(
            adventure=self.adventure,
            state=self.state,
            avatar=self.avatar,
            new_inventory_items=event.new_inventory_items,
            new_scene_id=event.new_scene_id,
            updated_entities=event.updated_entities,
            force_complete=bool(event.sequence_completed),
            script_context=script_context,
        )
        # Entering an activation scene also returns messages, without completing a chapter.
        event.sequence_completed = completed_since(self.state, open_seq_id) is not None
        if seq_messages:
            state_dirty = True
            for seq_msg in seq_messages:
                await self._save_chat_message("system", seq_msg)
                system_messages.append(seq_msg)
            system_messages.extend(
                await run_sequence_transition_hooks(
                    self.manager,
                    self._save_chat_message,
                    self.adventure,
                    completed_since(self.state, open_seq_id),
                    self.state.active_sequence_id,
                )
            )

        raw_win_guard = getattr(self.state, "completed_guard_expression", None) or getattr(
            self.adventure, "completed_guard_expression", None
        )
        win_guard = raw_win_guard.strip() if isinstance(raw_win_guard, str) else ""

        if win_guard:
            from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator

            is_win_met, _ = HardRuleEvaluator.check_guard_expression(
                win_guard, self.avatar, self.state, script_context=script_context
            )
            if is_win_met:
                event.game_completed = True
                if not event.status_note:
                    event.status_note = "Congratulations! You have achieved victory."
            elif event.game_completed:
                event.game_completed = False

        # Process Explicit Map Updates (Exits)
        if event.updated_exits:
            try:
                world_map = await AdventureLogic.get_or_create_map(
                    self.db, self.state.template_id, session_id=self.state.session_id
                )
                for up_exit in event.updated_exits:
                    # Update DB row and get exit_type
                    exit_res = await self.db.execute(
                        select(WorldExit).where(
                            WorldExit.session_id == self.state.session_id,
                            or_(
                                and_(
                                    WorldExit.from_scene_id == up_exit.from_scene_id,
                                    WorldExit.to_scene_id == up_exit.to_scene_id,
                                ),
                                and_(
                                    WorldExit.from_scene_id == up_exit.to_scene_id,
                                    WorldExit.to_scene_id == up_exit.from_scene_id,
                                    WorldExit.exit_type == "bidirectional",
                                ),
                            ),
                        )
                    )
                    exit_db = exit_res.scalars().first()
                    exit_type = exit_db.exit_type if exit_db else "one_way"

                    MapEngine.register_exit(
                        world_map,
                        up_exit.from_scene_id,
                        up_exit.to_scene_id,
                        is_locked=up_exit.is_locked,
                        exit_type=exit_type,
                    )
                    if exit_db:
                        was_locked = bool(exit_db.is_locked)
                        exit_db.is_locked = up_exit.is_locked
                        if was_locked and up_exit.is_locked is False:
                            exit_name = (
                                str(exit_db.label or "").strip()
                                or f"{up_exit.from_scene_id} -> {up_exit.to_scene_id}"
                            )
                            msg = f"Exit unlocked: {exit_name}."
                            await self._save_chat_message("system", msg)
                            system_messages.append(msg)
                            if exit_db.on_unlock_success_script:
                                msgs = await self.manager._execute_inline_script(
                                    exit_db.on_unlock_success_script,
                                    "on_unlock_success",
                                    exit_db.id,
                                )
                                system_messages.extend(msgs)
                            if exit_db.on_unlock_success_text:
                                await self._save_chat_message(
                                    "system", exit_db.on_unlock_success_text
                                )
                                system_messages.append(exit_db.on_unlock_success_text)
            except Exception as e:
                logger.error(f"Manual map exit update failed: {e}")

        # Auto-cleanup: remove items from NPC inventories if they are now in the scene or player inventory
        player_item_ids = {
            item.get("id")
            for item in (self.avatar.inventory or [])
            if isinstance(item, dict) and item.get("id")
        }
        obj_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id, WorldEntity.entity_type == "OBJECT"
            )
        )
        all_objs = obj_res.scalars().all()
        spawned_or_player_ids = set(player_item_ids)
        for obj in all_objs:
            # Only objects that lie in a scene count. Items held by an NPC are stored with
            # current_scene_id INVENTORY (given by the player, scripts or the manifest), and
            # adding them here would strip them from that NPC's inventory again.
            obj_state = states.get(obj.id, {})
            is_in_inv = obj_state.get("is_in_inventory", obj.is_in_inventory)
            scene_id = str(obj_state.get("current_scene_id", obj.current_scene_id) or "")
            if not is_in_inv and scene_id.upper() != INVENTORY_SCENE_ID:
                spawned_or_player_ids.add(obj.id)

        npc_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id, WorldEntity.entity_type == "NPC"
            )
        )
        all_npcs = npc_res.scalars().all()
        for npc in all_npcs:
            npc_inv = states.get(npc.id, {}).get("inventory", npc.inventory)
            if npc_inv and isinstance(npc_inv, list):
                cleaned_inv = []
                npc_inv_modified = False
                for item in npc_inv:
                    if isinstance(item, dict):
                        item_id = item.get("id")
                        if item_id and item_id in spawned_or_player_ids:
                            logger.info(
                                "[Turn %s] Removing item %s from NPC %s inventory during auto-sync cleanup.",
                                self.game_id,
                                item_id,
                                npc.id,
                            )
                            npc_inv_modified = True
                            continue
                    cleaned_inv.append(item)

                if npc_inv_modified:
                    if npc.id not in states:
                        states[npc.id] = {}
                    states[npc.id]["inventory"] = cleaned_inv
                    state_dirty = True

        system_messages.extend(await apply_world_memories(self, event))

        # Time Management: GM time requests, unless GM time control is off or time is paused.
        clock_settled = getattr(self.manager, "clock_settled", False) is True
        if not clock_settled and apply_gm_time_request(self.state, self.adventure, event):
            state_dirty = True

        if state_dirty:
            self.state.entity_states = merge_entity_states(
                base_states, states, self.state.entity_states
            )
            flag_modified(self.state, "entity_states")

        await self._apply_adventure_generator_tools(event)
        await self.db.flush()
        return system_messages
