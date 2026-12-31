from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING, Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.interaction.exit_access_flow import closed_on_way
from backend.engine.interaction.section_triggers import run_section_change_scripts
from backend.engine.turn.arrival_narration_flow import narrate_arrival
from backend.engine.interaction.travel_flow import apply_exit_travel
from backend.engine.interaction.container_detach import (
    carried_ids,
    detach_carried_items,
    entry_id,
)
from backend.engine.interaction.container_put import (
    put_items_into_container,
    run_container_items_removed_trigger,
)
from backend.engine.rules.rule_engine import ProtagonistDownError
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.game_clock_flow import stream_time_events
from backend.engine.party.companion_command import companion_order_command
from backend.engine.party.companion_inventory import GIVE, TAKE, transfer_companion_items
from backend.engine.party.companion_recruit import recruit_companion_command
from backend.engine.party.companion_loadout import (
    equip_companion,
    toggle_companion_ability,
    unequip_companion,
)
from backend.engine.world.dynamic_scene_flow import (
    prepare_dynamic_traversal_sse,
    sync_dynamic_scene_audio,
)
from backend.engine.world.dynamic_scene_media import drain_pending_dynamic_visuals
from backend.engine.interaction.npc_give import give_items_to_npc
from backend.engine.turn.walkthrough_reveal import reveal_current_walkthrough
from backend.engine.rules.walkthrough_unlocks import mark_revealed, walkthrough_status
from backend.engine.sessions.session_checkpoint_service import REASON_MANUAL_SAVE
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.sequence_hooks import (
    build_sequence_intro,
    completed_since,
    open_sequence_id,
    run_sequence_transition_hooks,
)
from backend.engine.debug_commands.debug_arrival import stream_debug_arrival
from backend.engine.interaction.scene_scripts import run_global_scene_scripts
from backend.engine.debug_commands.debug_engine import DebugEngine
from backend.engine.debug_commands.navigation_commands import DEBUG_GOTO_MARKER
from backend.engine.debug_commands.time_commands import TIME_CHANGED_MARKER
from backend.engine.interaction.action_guard_flow import (
    check_item_action_guard,
    split_guarded_items,
)
from backend.engine.interaction.map_engine import MapEngine
from backend.engine.interaction.switch_service import SwitchService
from backend.engine.interaction.trigger_service import TriggerService
from backend.engine.sessions.scene_entry import enter_scene
from backend.engine.interaction.switch_states import has_switch_config, state_label
from backend.models.chat import ChatMessage
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

if TYPE_CHECKING:
    from backend.engine.turn.turn_manager import GameTurnManager

logger = logging.getLogger(__name__)

# Party commands that chain a Game Master reaction turn: companion orders and recruiting.
_PARTY_REACTION_TAGS = {
    "[TRIGGER_COMPANION]": companion_order_command,
    "[TRIGGER_COMPANION_RECRUIT]": recruit_companion_command,
}
# Hero dialog handovers between the protagonist and the companion (companion_inventory.py).
_COMPANION_TRANSFER_TAGS = {"[TRIGGER_COMPANION_GIVE]": GIVE, "[TRIGGER_COMPANION_TAKE]": TAKE}
# Hero dialog loadout of the companion: equipment and ability switches (companion_loadout.py).
_COMPANION_LOADOUT_TAGS = {
    "[TRIGGER_COMPANION_EQUIP]": equip_companion,
    "[TRIGGER_COMPANION_UNEQUIP]": unequip_companion,
    "[TRIGGER_COMPANION_ABILITY]": toggle_companion_ability,
}


class TurnInteractionsManager:
    """Manages player interactions, slash commands, debug commands, switches, and containers."""

    def __init__(self, manager: GameTurnManager) -> None:
        self.manager = manager
        self.pending_pickup_trigger: dict[str, Any] | None = None
        self.pending_sequence_intro: dict[str, Any] | None = None
        self.pending_reaction_prompt: str | None = None
        self.pending_container_remove_trigger: tuple[Any, list[dict[str, Any]]] | None = None
        self.pending_switch_messages: list[Any] = []

    @property
    def db(self):
        return self.manager.db

    @property
    def game_id(self):
        return self.manager.game_id

    @property
    def user(self):
        return self.manager.user

    @property
    def state(self):
        return self.manager.state

    @property
    def avatar(self):
        return self.manager.avatar

    @property
    def adventure(self):
        return self.manager.adventure

    @property
    def stop_requested(self):
        return self.manager.stop_requested

    @stop_requested.setter
    def stop_requested(self, val):
        self.manager.stop_requested = val

    def _queue_checkpoint(self, *args, **kwargs):
        return self.manager._queue_checkpoint(*args, **kwargs)

    async def _persist_pending_checkpoints(self, *args, **kwargs):
        return await self.manager._persist_pending_checkpoints(*args, **kwargs)

    def _append_combat_log(self, *args, **kwargs):
        return self.manager._append_combat_log(*args, **kwargs)

    def _award_combat_victory_xp(self, *args, **kwargs):
        return self.manager._award_combat_victory_xp(*args, **kwargs)

    def _build_map_payload(self, *args, **kwargs):
        return self.manager._build_map_payload(*args, **kwargs)

    def _build_prompt_suggestions_payload(self, *args, **kwargs):
        return self.manager._build_prompt_suggestions_payload(*args, **kwargs)

    def _build_terminal_flags_payload(self, *args, **kwargs):
        return self.manager._build_terminal_flags_payload(*args, **kwargs)

    async def _check_special_action_unlocks(self, *args, **kwargs):
        return await self.manager._check_special_action_unlocks(*args, **kwargs)

    def _consume_item_now(self, *args, **kwargs):
        return self.manager._consume_item_now(*args, **kwargs)

    def _emit_combat_final(self, *args, **kwargs):
        return self.manager._emit_combat_final(*args, **kwargs)

    async def _finalize_session(self, *args, **kwargs):
        return await self.manager._finalize_session(*args, **kwargs)

    async def _find_scene_npc_by_hint(self, *args, **kwargs):
        return await self.manager._find_scene_npc_by_hint(*args, **kwargs)

    def _is_container_item(self, *args, **kwargs):
        return self.manager._is_container_item(*args, **kwargs)

    def _is_container_locked(self, *args, **kwargs):
        return self.manager._is_container_locked(*args, **kwargs)

    def _is_npc_defeated(self, *args, **kwargs):
        return self.manager._is_npc_defeated(*args, **kwargs)

    def _normalize_loot_items(self, *args, **kwargs):
        return self.manager._normalize_loot_items(*args, **kwargs)

    def _read_combat_state(self, *args, **kwargs):
        return self.manager._read_combat_state(*args, **kwargs)

    def _run_llm_cycle(self, *args, **kwargs):
        return self.manager._run_llm_cycle(*args, **kwargs)

    async def _save_chat_message(self, *args, **kwargs):
        return await self.manager._save_chat_message(*args, **kwargs)

    def _set_combat_state(self, *args, **kwargs):
        return self.manager._set_combat_state(*args, **kwargs)

    async def _spawn_scene_item(self, *args, **kwargs):
        return await self.manager._spawn_scene_item(*args, **kwargs)

    async def _resolve_traversal_exit(self, exit_ref: str) -> WorldExit | None:
        """Resolves an exit by DB id or 'FROM::TO' scene composite key."""
        from sqlalchemy import and_, func, or_

        if "::" in exit_ref:
            parts = exit_ref.split("::", 1)
            from_id, to_id = parts[0].strip(), parts[1].strip()
            exit_res = await self.db.execute(
                select(WorldExit)
                .where(
                    or_(
                        WorldExit.session_id == self.state.session_id,
                        and_(
                            WorldExit.template_id == self.state.template_id,
                            WorldExit.session_id.is_(None),
                        ),
                    ),
                    or_(
                        and_(
                            func.lower(WorldExit.from_scene_id) == from_id.lower(),
                            func.lower(WorldExit.to_scene_id) == to_id.lower(),
                        ),
                        and_(
                            WorldExit.exit_type == "bidirectional",
                            func.lower(WorldExit.from_scene_id) == to_id.lower(),
                            func.lower(WorldExit.to_scene_id) == from_id.lower(),
                        ),
                    ),
                )
                .order_by(WorldExit.session_id.is_(None))
            )
            return exit_res.scalars().first()

        clean_ref = exit_ref.strip()
        exit_res = await self.db.execute(
            select(WorldExit)
            .where(
                or_(
                    WorldExit.session_id == self.state.session_id,
                    and_(
                        WorldExit.template_id == self.state.template_id,
                        WorldExit.session_id.is_(None),
                    ),
                ),
                or_(
                    WorldExit.id == clean_ref,
                    func.lower(WorldExit.id) == clean_ref.lower(),
                ),
            )
            .order_by(WorldExit.session_id.is_(None))
        )
        return exit_res.scalars().first()

    async def _record_map_traversal(
        self, from_scene_id: str, scene: WorldScene, world_exit: WorldExit
    ) -> None:
        """Adds the used exit and the new scene to the session's world map."""
        try:
            world_map = await AdventureLogic.get_or_create_map(
                self.db, self.state.template_id, session_id=self.state.session_id
            )
            MapEngine.register_exit(
                world_map,
                from_scene_id,
                scene.id,
                exit_label=world_exit.label or "",
                is_locked=bool(world_exit.is_locked),
                exit_type=world_exit.exit_type or "one_way",
            )
            MapEngine.register_visit(
                world_map,
                scene.id,
                label=scene.label,
                description=scene.description,
                image_url=scene.image_url,
            )
        except Exception as exc:
            logger.error("Map update failed during exit traversal: %s", exc)

    async def _fire_traversal_triggers(
        self,
        current_scene_id: str,
        world_exit: WorldExit,
    ) -> list[str]:
        """Fires on_leave_scene, on_open_exit, and on_exit_used triggers."""
        from sqlalchemy import and_, or_

        messages: list[str] = []
        old_sc_res = await self.db.execute(
            select(WorldScene)
            .where(
                or_(
                    WorldScene.session_id == self.state.session_id,
                    and_(
                        WorldScene.template_id == self.state.template_id,
                        WorldScene.session_id.is_(None),
                    ),
                ),
                WorldScene.id == current_scene_id,
            )
            .order_by(WorldScene.session_id.is_(None))
        )
        old_scene = old_sc_res.scalars().first()
        if old_scene and (old_scene.on_leave_scene_script or old_scene.on_leave_scene_text):
            msgs = await TriggerService.execute_trigger(
                self.db,
                self.state,
                "on_leave_scene",
                old_scene.id,
                script_code=old_scene.on_leave_scene_script,
                narrative_text=old_scene.on_leave_scene_text,
            )
            messages.extend(msgs)
        messages.extend(
            await run_global_scene_scripts(self.manager, "on_leave_scene", current_scene_id)
        )

        if world_exit.on_open_exit_script or world_exit.on_open_exit_text:
            msgs = await TriggerService.execute_trigger(
                self.db,
                self.state,
                "on_open_exit",
                world_exit.id,
                script_code=world_exit.on_open_exit_script,
                narrative_text=world_exit.on_open_exit_text,
            )
            messages.extend(msgs)

        if getattr(world_exit, "on_exit_used_script", None) or getattr(
            world_exit, "on_exit_used_text", None
        ):
            msgs = await TriggerService.execute_trigger(
                self.db,
                self.state,
                "on_exit_used",
                world_exit.id,
                script_code=world_exit.on_exit_used_script,
                narrative_text=world_exit.on_exit_used_text,
            )
            messages.extend(msgs)

        return messages

    async def _handle_traverse_exit(
        self, exit_ref: str, language: str | None = None
    ) -> AsyncGenerator[str]:
        """Performs scene exit traversal and triggers an LLM narration pass for the new scene."""
        import json

        from sqlalchemy import and_, func, or_

        current_scene_id = str(self.state.current_scene_id or "").strip()
        world_exit = await self._resolve_traversal_exit(exit_ref)

        if not world_exit:
            err = f"Exit '{exit_ref}' not found."
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': err})}\n\n"
            return

        if world_exit.is_locked:
            err = str(world_exit.lock_description or "The way is locked.")
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': err})}\n\n"
            return

        if world_exit.from_scene_id.lower() == current_scene_id.lower():
            target_scene_id = world_exit.to_scene_id
        elif (
            str(world_exit.exit_type or "").lower() == "bidirectional"
            and world_exit.to_scene_id.lower() == current_scene_id.lower()
        ):
            target_scene_id = world_exit.from_scene_id
        else:
            err = "This exit does not connect to the current scene."
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': err})}\n\n"
            return

        closed = await closed_on_way(
            self.db, self.state, world_exit, current_scene_id, self.manager.adventure
        )
        if closed is not None:
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': closed.text})}\n\n"
            return

        loot_note = await self.manager.combat.settle_loot_on_scene_exit()
        if loot_note:
            self.db.add(
                ChatMessage(session_id=self.state.session_id, role="system", content=loot_note)
            )
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': loot_note})}\n\n"

        async for chunk in prepare_dynamic_traversal_sse(
            interactions=self, exit_ref=exit_ref, language=language
        ):
            yield chunk

        scene_res = await self.db.execute(
            select(WorldScene)
            .where(
                or_(
                    WorldScene.session_id == self.state.session_id,
                    and_(
                        WorldScene.template_id == self.state.template_id,
                        WorldScene.session_id.is_(None),
                    ),
                ),
                or_(
                    WorldScene.id == target_scene_id,
                    func.lower(WorldScene.id) == str(target_scene_id).lower(),
                ),
            )
            .order_by(WorldScene.session_id.is_(None))
        )
        scene = scene_res.scalars().first()
        if not scene:
            err = "The target scene is not available."
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': err})}\n\n"
            return

        for m in await self._fire_traversal_triggers(current_scene_id, world_exit):
            role = getattr(m, "role", "system")
            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(m)})}\n\n"

        self.state.current_scene_id = scene.id
        sync_dynamic_scene_audio(self.state, scene.id)
        for msg in await enter_scene(
            self.db,
            self.state,
            current_scene_id,
            world_exit=world_exit,
            adventure=self.manager.adventure,
        ):
            self.db.add(ChatMessage(session_id=self.state.session_id, role="system", content=msg))
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': msg})}\n\n"
        journey = apply_exit_travel(self.manager, world_exit)
        for msg in journey:
            self.db.add(ChatMessage(session_id=self.state.session_id, role="system", content=msg))
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': msg})}\n\n"
        await self._record_map_traversal(current_scene_id, scene, world_exit)
        await drain_pending_dynamic_visuals(
            self.db,
            self.state,
            getattr(self.manager, "pending_dynamic_visuals", None),
            only_done=True,
        )
        await self.db.commit()

        if scene.on_enter_scene_script or scene.on_enter_scene_text:
            msgs = await TriggerService.execute_trigger(
                self.db,
                self.state,
                "on_enter_scene",
                scene.id,
                script_code=scene.on_enter_scene_script,
                narrative_text=scene.on_enter_scene_text,
            )
            for m in msgs:
                yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': m})}\n\n"
        for m in await run_global_scene_scripts(self.manager, "on_enter_scene", scene.id):
            role = getattr(m, "role", "system")
            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(m)})}\n\n"
        for m in await run_section_change_scripts(self.manager, current_scene_id, scene.id):
            role = getattr(m, "role", "system")
            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(m)})}\n\n"

        # Narrate the new scene (the GM may not move the player on).
        exit_label = world_exit.label or "the exit"
        scene_label = scene.label or target_scene_id
        journey_text = f" {journey[0]} Mention the journey in a sentence." if journey else ""
        narration_prompt = (
            f"[SCENE_TRANSITION] The player moves through {exit_label} and enters {scene_label}."
            f"{journey_text} "
            f"Describe the new location vividly: atmosphere, key details, and anything immediately notable. "
            f"Do not summarize previous events, and do not repeat, echo, or reply to dialogue from the previous scene as if it were spoken here."
        )
        async for chunk in narrate_arrival(self, scene, narration_prompt, language):
            yield chunk

    async def _handle_debug(self, user_msg: str) -> AsyncGenerator[str]:
        cmd_args = user_msg[7:].strip()
        debug_info = await DebugEngine.handle_debug_command(
            self.db,
            self.state,
            cmd_args,
            user=self.user,
            adventure=self.adventure,
            avatar=self.avatar,
        )

        # Handle status overrides from debug engine
        if debug_info.startswith("[TRIGGER_GAME_OVER]"):
            await self._finalize_session("game_over", debug_info)
            debug_info = "DEBUG: Session forced to GAME OVER."
        elif debug_info.startswith("[TRIGGER_GAME_COMPLETED]"):
            await self._finalize_session("completed", debug_info)
            debug_info = "DEBUG: Session forced to COMPLETED."
        elif debug_info.startswith("[TRIGGER_WALKTHROUGH_REVEAL_FREE]"):
            current = walkthrough_status(self.manager.adventure, self.state)["current"]
            if current:
                mark_revealed(self.state, current["sequence_id"])
            debug_info = debug_info[33:].strip()
        elif debug_info.startswith("[TRIGGER_GEN_ITEM]"):
            prompt = debug_info.replace("[TRIGGER_GEN_ITEM]", "").strip()
            async for chunk in self._handle_debug_gen_item(prompt):
                yield chunk
            return
        elif debug_info.startswith(DEBUG_GOTO_MARKER):
            scene_id = debug_info[len(DEBUG_GOTO_MARKER) :].strip()
            async for chunk in stream_debug_arrival(self.manager, scene_id):
                yield chunk
            debug_info = f"DEBUG: Teleported to '{scene_id}'."
        elif debug_info.startswith(TIME_CHANGED_MARKER):
            debug_info = debug_info[len(TIME_CHANGED_MARKER) :].strip()
            async for chunk in stream_time_events(self.manager):
                yield chunk
        elif debug_info.startswith("[TRIGGER_NPC_DROP_ITEMS]"):
            dropped_info = await self._debug_drop_npc_items()
            debug_info = f"DEBUG: {dropped_info}"

        # New: Combat Debug Commands
        elif cmd_args == "win_fight":
            combat = self._read_combat_state()
            if combat and combat.get("active"):
                combat["active"] = False
                combat["outcome"] = "victory"
                combat["enemy"]["hp"] = 0

                # Mirror normal victory behavior so debug wins can be used for loot testing.
                enemy_id = combat["enemy"]["id"]
                enemy_res = await self.db.execute(
                    select(WorldEntity).where(
                        WorldEntity.id == enemy_id,
                        WorldEntity.session_id == self.game_id,
                    )
                )
                enemy_ent = enemy_res.scalars().first()

                xp_gained = 0
                if enemy_ent:
                    xp_gained = self._award_combat_victory_xp(enemy_ent)
                combat["status_note"] = f"Combat won via debug command. (+{xp_gained} XP)"

                loot_items = await self._normalize_loot_items(
                    list(
                        combat.get("enemy", {}).get("inventory")
                        or (enemy_ent.inventory if enemy_ent else [])
                        or []
                    )
                )
                combat["loot_pending"] = bool(loot_items)
                combat["loot_items"] = loot_items

                states = dict(self.state.entity_states or {})
                if enemy_id not in states:
                    states[enemy_id] = {}
                states[enemy_id]["hp"] = 0
                states[enemy_id]["inventory"] = []
                enemy_is_killable = (
                    states[enemy_id].get("is_killable")
                    if "is_killable" in states[enemy_id]
                    else enemy_ent.is_killable
                    if enemy_ent
                    else True
                )
                if enemy_is_killable:
                    states[enemy_id]["is_defeated"] = True
                    states[enemy_id]["is_attackable"] = False
                self.state.entity_states = states
                flag_modified(self.state, "entity_states")

                self._append_combat_log(combat, combat["status_note"], "outcome")
                if loot_items:
                    loot_msg = "Victory! Loot available. Use /loot take <item>, /loot leave <item>, /loot done"
                    self._append_combat_log(combat, loot_msg, "loot")
                self._set_combat_state(combat)
                debug_info = (
                    f"DEBUG: Combat forced to VICTORY (loot phase enabled). (+{xp_gained} XP)"
                )

        elif cmd_args == "loose_fight":
            combat = self._read_combat_state()
            if combat and combat.get("active"):
                combat["active"] = False
                combat["outcome"] = "defeat"
                combat["player"]["hp"] = 0
                combat["status_note"] = "Combat lost via debug command."

                # Sync back to avatar
                self.avatar.hp = 0

                self._append_combat_log(combat, combat["status_note"], "outcome")
                self._set_combat_state(combat)
                debug_info = "DEBUG: Combat forced to DEFEAT."

        if debug_info.startswith("[DEBUG_LOG_OFF]"):
            await self.db.commit()
            map_payload = await self._build_map_payload()
            final_data = jsonable_encoder(
                {
                    **map_payload,
                    "sheet": await AdventureLogic.build_sheet_snapshot(
                        self.avatar, self.state, self.db
                    ),
                    "combat": AdventureLogic.get_combat_snapshot(self.state),
                    "awards": self.adventure.awards if self.adventure else [],
                    "game_over_reason": self.state.session.status_note
                    if self.state.session
                    else None,
                    **self._build_prompt_suggestions_payload(),
                    **self._build_terminal_flags_payload(),
                    "status": "success",
                }
            )
            yield f"event: final\ndata: {json.dumps(final_data)}\n\n"
            return

        # Save the user's /debug command to DB so it can be deleted in debug mode.
        user_chat_msg = ChatMessage(session_id=self.state.session_id, role="user", content=user_msg)
        self.db.add(user_chat_msg)
        await self.db.flush()
        user_msg_id = str(user_chat_msg.id)

        # Send debug info as a system message so it appears in chat.
        # Include both IDs so the frontend can attach them for deletion.
        system_chat_msg = ChatMessage(
            session_id=self.state.session_id, role="system", content=debug_info
        )
        self.db.add(system_chat_msg)
        await self.db.flush()
        system_msg_id = str(system_chat_msg.id)

        await self.db.commit()
        yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': debug_info, 'is_debug': True, 'id': system_msg_id, 'user_msg_id': user_msg_id})}\n\n"

        final_data = jsonable_encoder(
            {
                "sheet": await AdventureLogic.build_sheet_snapshot(
                    self.avatar, self.state, self.db
                ),
                "entities": await AdventureLogic.build_session_entities(self.db, self.state),
                "combat": AdventureLogic.get_combat_snapshot(self.state),
                **self._build_prompt_suggestions_payload(),
                **self._build_terminal_flags_payload(),
                "status": "success",
            }
        )
        yield f"event: final\ndata: {json.dumps(final_data)}\n\n"

    async def _handle_debug_gen_item(self, prompt: str) -> AsyncGenerator[str]:
        """Debug helper to force-generate an item based on a prompt."""
        instruction = (
            f"DEBUG COMMAND: The user wants you to generate an item now. Instruction: {prompt}"
        )
        # We temporarily set the prompt as if it was the user message
        async for chunk in self._run_llm_cycle(instruction, self.avatar):
            yield chunk

        map_payload = await self._build_map_payload()
        final_data = jsonable_encoder(
            {
                **map_payload,
                "sheet": await AdventureLogic.build_sheet_snapshot(
                    self.avatar, self.state, self.db
                ),
                "combat": AdventureLogic.get_combat_snapshot(self.state),
                "awards": self.adventure.awards,
                "game_over_reason": self.state.session.status_note if self.state.session else None,
                **self._build_prompt_suggestions_payload(),
                **self._build_terminal_flags_payload(),
                "status": "success",
            }
        )
        yield f"event: final\ndata: {json.dumps(final_data)}\n\n"

    async def _debug_drop_npc_items(self) -> str:
        # Find all NPCs in the current scene
        res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id,
                WorldEntity.entity_type == "NPC",
                WorldEntity.current_scene_id == self.state.current_scene_id,
            )
        )
        npcs = res.scalars().all()
        if not npcs:
            return "No NPCs found in the current scene."

        overrides = self.state.entity_states or {}
        dropped_items_summary = []

        for npc in npcs:
            # Determine NPC's current inventory
            npc_inv = overrides.get(npc.id, {}).get("inventory")
            if npc_inv is None:
                npc_inv = npc.inventory or []

            if not npc_inv:
                continue

            # Drop each item in scene
            for item in npc_inv:
                await self._spawn_scene_item(item)
                dropped_items_summary.append(f"{item.get('name') or 'Item'} (from {npc.name})")

            # Clear NPC's inventory in DB
            npc.inventory = []
            self.db.add(npc)

            # Clear NPC's inventory in session state overrides
            states = dict(self.state.entity_states or {})
            if npc.id not in states:
                states[npc.id] = {}
            states[npc.id]["inventory"] = []
            self.state.entity_states = states
            flag_modified(self.state, "entity_states")

        if not dropped_items_summary:
            return "No items to drop from NPCs in the current scene."

        return f"Dropped NPC items: {', '.join(dropped_items_summary)}"

    @staticmethod
    def _is_switch_entity(entity: WorldEntity | dict[str, Any] | None) -> bool:
        return has_switch_config(entity)

    def _is_item_take_locked(self, item_or_ent: Any) -> bool:
        if not item_or_ent:
            return False
        if isinstance(item_or_ent, dict):
            item_id = str(item_or_ent.get("id") or "").strip()
            item_type = str(item_or_ent.get("item_type") or "").upper()
            meta = dict(item_or_ent.get("metadata_json") or {})
            direct_locked = item_or_ent.get("locked")
        else:
            item_id = str(getattr(item_or_ent, "id", "") or "").strip()
            item_type = str(getattr(item_or_ent, "item_type", "") or "").upper()
            meta = dict(getattr(item_or_ent, "metadata_json", None) or {})
            direct_locked = None

        if item_type in {"CONTAINER", "CONTAINER_SWITCH", "SWITCH"}:
            return False

        states = self.state.entity_states if isinstance(self.state.entity_states, dict) else {}
        if item_id:
            override = states.get(item_id)
            if override is None:
                for key, val in states.items():
                    if str(key).upper() == item_id.upper():
                        override = val
                        break
            if isinstance(override, dict) and isinstance(override.get("locked"), bool):
                return override["locked"]

        if isinstance(direct_locked, bool):
            return direct_locked
        return bool(meta.get("locked") is True)

    @staticmethod
    def _switch_config(entity: WorldEntity) -> dict[str, Any]:
        metadata_json = dict(getattr(entity, "metadata_json", None) or {})
        config = metadata_json.get("switch")
        return config if isinstance(config, dict) else {}

    @staticmethod
    def _parse_switch_args(raw_args: str) -> tuple[str, str, str | None] | None:
        raw = (raw_args or "").strip()
        if not raw:
            return None

        quoted = re.match(r'^\s*"(?P<target>.+?)"\s+(?P<state>\S+)(?:\s+(?P<code>\S+))?\s*$', raw)
        if quoted:
            target = quoted.group("target").strip()
            state = quoted.group("state").strip().upper()
            code = quoted.group("code")
            return target, state, (code.strip() if code else None)

        parts = raw.split()
        if len(parts) < 2:
            return None

        target = parts[0].strip()
        state = parts[1].strip().upper()
        code = parts[2].strip() if len(parts) >= 3 else None
        return target, state, code

    @staticmethod
    def _is_carried_or_equipped(avatar: Any, entity_id: str) -> bool:
        if avatar is None:
            return False
        wanted = str(entity_id or "").strip().upper()
        if not wanted:
            return False
        items = list(getattr(avatar, "inventory", None) or []) + list(
            (getattr(avatar, "equipment", None) or {}).values()
        )
        for item in items:
            raw = item.get("id") if isinstance(item, dict) else item
            if str(raw or "").strip().upper() == wanted:
                return True
        return False

    def _switch_in_reach(self, ent: WorldEntity, states: Any) -> bool:
        """A visible switch in the current scene, or a portable/equipped one the player carries."""
        override = states.get(ent.id, {}) if isinstance(states, dict) else {}
        if bool(override.get("is_hidden", ent.is_hidden)):
            return False
        if bool(override.get("is_in_inventory", ent.is_in_inventory)):
            return True
        if TurnInteractionsManager._is_carried_or_equipped(getattr(self, "avatar", None), ent.id):
            return True
        current_scene_id = override.get("current_scene_id", ent.current_scene_id)
        return current_scene_id == self.state.current_scene_id

    def _on_scene_floor(self, ent: WorldEntity, states: Any) -> bool:
        """Visible, not carried, and in the current scene (session overrides win over the row)."""
        override = states.get(ent.id, {}) if isinstance(states, dict) else {}
        if bool(override.get("is_hidden", ent.is_hidden)):
            return False
        if bool(override.get("is_in_inventory", ent.is_in_inventory)):
            return False
        current_scene_id = override.get("current_scene_id", ent.current_scene_id)
        return current_scene_id == self.state.current_scene_id

    async def _resolve_scene_switch(self, target_hint: str) -> WorldEntity | None:
        hint = (target_hint or "").strip().lower()
        if not hint:
            return None

        ent_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id,
                WorldEntity.entity_type == "OBJECT",
            )
        )
        candidates = ent_res.scalars().all()
        states = self.state.entity_states or {}

        best: tuple[int, WorldEntity] | None = None
        for ent in candidates:
            if not self._is_switch_entity(ent):
                continue

            if not self._switch_in_reach(ent, states):
                continue

            id_token = str(ent.id or "").strip().lower()
            name_token = str(ent.name or "").strip().lower()
            token = ""
            if id_token and id_token == hint:
                token = id_token
            elif name_token and name_token == hint:
                token = name_token
            elif id_token and id_token in hint:
                token = id_token
            elif name_token and name_token in hint:
                token = name_token

            if not token:
                continue

            candidate = (len(token), ent)
            if best is None or candidate[0] > best[0]:
                best = candidate

        return best[1] if best else None

    def _switch_story_flags(self) -> dict[str, bool]:
        states = self.state.entity_states or {}
        raw = states.get("__switch_story_flags__")
        if not isinstance(raw, dict):
            return {}
        return {str(k): bool(v) for k, v in raw.items()}

    def _set_switch_story_flag(self, key: str) -> None:
        key_clean = str(key or "").strip()
        if not key_clean:
            return
        states = dict(self.state.entity_states or {})
        flags = states.get("__switch_story_flags__")
        if not isinstance(flags, dict):
            flags = {}
        flags[key_clean] = True
        states["__switch_story_flags__"] = flags
        self.state.entity_states = states
        flag_modified(self.state, "entity_states")

    def _avatar_inventory_ids(self) -> set[str]:
        ids: set[str] = set()
        for item in self.avatar.inventory or []:
            if not isinstance(item, dict):
                continue
            raw_id = str(item.get("id") or "").strip().upper()
            if raw_id:
                ids.add(raw_id)
        return ids

    async def _apply_switch_outcomes(self, outcomes: list[Any], on_state: str) -> list[str]:
        messages: list[str] = []
        for outcome in outcomes:
            if not isinstance(outcome, dict):
                continue
            if str(outcome.get("on_state") or "").strip().upper() != on_state.upper():
                continue
            effects = outcome.get("effects")
            if not isinstance(effects, list):
                continue
            for effect in effects:
                if not isinstance(effect, dict):
                    continue
                effect_type = str(effect.get("type") or "").strip().lower()
                if effect_type == "story_flag":
                    key = str(effect.get("key") or "").strip()
                    if key:
                        self._set_switch_story_flag(key)
                elif effect_type == "unlock_exit":
                    target_id = str(effect.get("target_id") or "").strip()
                    if not target_id:
                        continue
                    exit_res = await self.db.execute(
                        select(WorldExit).where(
                            WorldExit.session_id == self.state.session_id,
                            WorldExit.id == target_id,
                        )
                    )
                    ex = exit_res.scalars().first()
                    if ex and ex.is_locked:
                        ex.is_locked = False
                        messages.append(f"Exit unlocked: {ex.label or ex.id}.")
                elif effect_type in {"unlock_container", "unlock_item"}:
                    target_id = str(effect.get("target_id") or "").strip()
                    if not target_id:
                        continue
                    states = dict(self.state.entity_states or {})
                    entry = dict(states.get(target_id) or {})
                    entry["locked"] = False
                    states[target_id] = entry
                    self.state.entity_states = states
                    flag_modified(self.state, "entity_states")
                    label = "Container" if effect_type == "unlock_container" else "Item"
                    messages.append(f"{label} unlocked: {target_id}.")
                elif effect_type == "lock_item":
                    target_id = str(effect.get("target_id") or "").strip()
                    if not target_id:
                        continue
                    states = dict(self.state.entity_states or {})
                    entry = dict(states.get(target_id) or {})
                    entry["locked"] = True
                    states[target_id] = entry
                    self.state.entity_states = states
                    flag_modified(self.state, "entity_states")
                    messages.append(f"Item locked: {target_id}.")
        return messages

    async def _resolve_switch_command_args(
        self, switch_args: str
    ) -> tuple[WorldEntity | None, str, str, str | None] | None:
        """Parses `/switch` / `/flip` arguments, supporting unquoted multi-word switch names."""
        raw = (switch_args or "").strip()
        if not raw:
            return None
        if raw.startswith('"'):
            parsed = self._parse_switch_args(raw)
            if not parsed:
                return None
            target_hint, target_state, provided_code = parsed
            return (
                await self._resolve_scene_switch(target_hint),
                target_hint,
                target_state,
                provided_code,
            )

        parts = raw.split()
        if len(parts) < 2:
            return None

        # Candidate splits: (target_hint, state, code), preferring full prefix when 3+ tokens.
        candidates: list[tuple[str, str, str | None]] = []
        if len(parts) >= 3:
            candidates.append((" ".join(parts[:-1]), parts[-1].upper(), None))
            candidates.append((" ".join(parts[:-2]), parts[-2].upper(), parts[-1]))
        candidates.append((parts[0], parts[1].upper(), parts[2] if len(parts) >= 3 else None))

        fallback: tuple[WorldEntity, str, str, str | None] | None = None
        for target_hint, target_state, provided_code in candidates:
            ent = await self._resolve_scene_switch(target_hint)
            if not ent:
                continue
            states = self._switch_config(ent).get("states") or []
            allowed = {str(s).strip().upper() for s in states if str(s).strip()}
            if target_state in allowed:
                return ent, target_hint, target_state, provided_code
            if fallback is None:
                fallback = (ent, target_hint, target_state, provided_code)

        if fallback is not None:
            return fallback
        target_hint, target_state, provided_code = candidates[-1]
        return None, target_hint, target_state, provided_code

    async def _execute_switch_command(self, switch_args: str) -> str:
        resolved = await self._resolve_switch_command_args(switch_args)
        if not resolved:
            return "Usage: /switch <target> <state> [code] (quote target if it contains spaces)."

        switch_entity, target_hint, target_state, provided_code = resolved
        if not switch_entity:
            return f"No switch named '{target_hint}' was found in the current scene."

        config = self._switch_config(switch_entity)
        states = config.get("states")
        if not isinstance(states, list) or len(states) < 2:
            return f"{switch_entity.name} has no valid switch configuration."

        allowed_states = [str(state).strip().upper() for state in states if str(state).strip()]
        if target_state not in allowed_states:
            return f"Invalid state '{target_state}'. Allowed states: {', '.join(allowed_states)}."

        session_states = dict(self.state.entity_states or {})
        entry = dict(session_states.get(switch_entity.id) or {})
        raw_disabled = entry.get("disabled_switch_states")
        if not isinstance(raw_disabled, list):
            raw_disabled = config.get("disabled_states") or []
        disabled_states = {str(s).strip().upper() for s in raw_disabled if str(s).strip()}
        if target_state in disabled_states:
            return f"{state_label(config, target_state)} on {switch_entity.name} is currently disabled."
        configured_current = str(config.get("initial_state") or allowed_states[0]).strip().upper()
        current_state = str(entry.get("switch_state") or configured_current).strip().upper()
        if current_state == target_state:
            return f"{switch_entity.name} is already set to {state_label(config, target_state)}."
        sw_meta = dict(switch_entity.metadata_json or {})
        raw_min = sw_meta.get("min_items")
        if (
            str(switch_entity.item_type or "").upper() in {"CONTAINER", "CONTAINER_SWITCH"}
            and isinstance(raw_min, (int, float))
            and int(raw_min) > 0
            and target_state != configured_current
        ):
            min_req = int(raw_min)
            c_items = await self._get_container_inventory(switch_entity, None)
            if len(c_items) < min_req:
                unit = "item" if min_req == 1 else "items"
                return f"{switch_entity.name} requires at least {min_req} {unit} inside before switching (currently {len(c_items)})."

        transition = SwitchService.resolve_transition(config, current_state, target_state)
        script_context = await self.manager._build_script_context()
        runner = self.manager._get_script_runner()

        if transition is not None:
            allowed, fail_msg = SwitchService.evaluate_transition_gates(
                transition=transition,
                context=script_context,
                provided_code=provided_code,
                avatar_inventory_ids=self._avatar_inventory_ids(),
                story_flags=self._switch_story_flags(),
                switch_name=switch_entity.name,
            )
            if not allowed:
                SwitchService.execute_transition_triggers(
                    runner=runner,
                    config=config,
                    transition=transition,
                    success=False,
                    context=script_context,
                    switch_id=switch_entity.id,
                )
                self.pending_switch_messages = await self.manager._apply_script_changeset(
                    script_context.changeset
                )
                return fail_msg or f"{switch_entity.name} does not move."

        if target_state != configured_current:
            from backend.engine.interaction.item_resource_flow import check_and_spend_item_resource

            spend = await check_and_spend_item_resource(self.manager, switch_entity)
            if not spend["allowed"]:
                return spend["message"] or f"{switch_entity.name} has no charges left."
            session_states = dict(self.state.entity_states or {})
            entry = dict(session_states.get(switch_entity.id) or {})

        entry["switch_state"] = target_state
        session_states[switch_entity.id] = entry
        self.state.entity_states = session_states
        flag_modified(self.state, "entity_states")
        if switch_entity.id in script_context.switches._entities:
            script_context.switches._entities[switch_entity.id]["switch_state"] = target_state

        SwitchService.execute_transition_triggers(
            runner=runner,
            config=config,
            transition=transition,
            success=True,
            context=script_context,
            switch_id=switch_entity.id,
        )
        # Script narration/system messages are persisted and shown as their own chat entries
        # by _apply_script_changeset; repeating them here would duplicate them.
        self.pending_switch_messages = await self.manager._apply_script_changeset(
            script_context.changeset
        )

        narration = config.get("narration") if isinstance(config.get("narration"), dict) else {}
        state_change_notes = (
            narration.get("on_state_change")
            if isinstance(narration.get("on_state_change"), dict)
            else {}
        )
        state_note = str(state_change_notes.get(target_state) or "").strip()
        trans_success_msg = (
            str(transition.get("success_message") or "").strip() if transition else ""
        )

        outcome_notes = await self._apply_switch_outcomes(
            config.get("outcomes") if isinstance(config.get("outcomes"), list) else [], target_state
        )
        message = f"{switch_entity.name} set to {state_label(config, target_state)}."
        if trans_success_msg:
            message = f"{message} {trans_success_msg}"
        if state_note:
            message = f"{message} {state_note}"
        if outcome_notes:
            message = f"{message} {' '.join(outcome_notes)}"
        return message

    async def _handle_slash(self, user_msg: str, response: str) -> AsyncGenerator[str]:
        # Set when a take_direct picked up an item configured with a pickup trigger.
        self.pending_pickup_trigger: dict[str, Any] | None = None
        # Set when the command completed a sequence: the caller narrates the new chapter.
        self.pending_sequence_intro: dict[str, Any] | None = None
        # Set when the command wants a Game Master reaction (e.g. items given to an NPC).
        self.pending_reaction_prompt: str | None = None
        self.pending_container_remove_trigger = None
        self.pending_switch_messages = []
        # Handle /map specifically (doesn't use CommandParser)
        if user_msg.lower() == "/map":
            map_payload = await self._build_map_payload()
            final_data = jsonable_encoder(
                {
                    **map_payload,
                    "sheet": await AdventureLogic.build_sheet_snapshot(
                        self.avatar, self.state, self.db
                    ),
                    **self._build_prompt_suggestions_payload(),
                    **self._build_terminal_flags_payload(),
                }
            )
            yield f"event: final\ndata: {json.dumps(final_data)}\n\n"
            return

        if response.startswith("[TRIGGER_TAKE_DIRECT]"):
            entity_id_or_name = response[21:].strip()
            take_npc = await self._find_scene_npc_by_hint(entity_id_or_name)
            if take_npc and self._is_npc_defeated(take_npc):
                msg = f"{take_npc.name} is defeated. Only inspect is available."
                yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': msg})}\n\n"
                async for chunk in self._emit_combat_final(msg):
                    yield chunk
                return

            # Find an OBJECT in the current scene, matching by name or ID (case-insensitive).
            # Location and visibility come from the session overrides first: crafted or
            # revealed items keep is_hidden=True on their row and are shown via entity_states.
            ent_res = await self.db.execute(
                select(WorldEntity).where(
                    WorldEntity.session_id == self.game_id,
                    WorldEntity.entity_type == "OBJECT",
                )
            )
            # Session copies only: template objects never leak into a running session.
            overrides = self.state.entity_states or {}
            candidates = [c for c in ent_res.scalars().all() if self._on_scene_floor(c, overrides)]
            hint_lower = entity_id_or_name.lower()
            ent = None
            for candidate in candidates:
                if candidate.id and candidate.id.lower() == hint_lower:
                    ent = candidate
                    break
                if candidate.name and candidate.name.lower() == hint_lower:
                    ent = candidate
                    break

            already_in_inv = bool(
                ent
                and any(
                    (isinstance(i, dict) and str(i.get("id") or "").lower() == ent.id.lower())
                    or (isinstance(i, str) and i.lower() == ent.id.lower())
                    for i in (self.avatar.inventory or [])
                )
            )

            guard_reason: str | None = None
            if (
                ent
                and not already_in_inv
                and not self._is_item_take_locked(ent)
                and ent.is_portable
            ):
                guard_ok, reason = await check_item_action_guard(self.manager, ent, "pickup")
                if not guard_ok:
                    guard_reason = reason or f"{ent.name} cannot be picked up right now."

            if ent and already_in_inv:
                ent.is_in_inventory = True
                ent.current_scene_id = "INVENTORY"
                states = dict(self.state.entity_states or {})
                states.setdefault(ent.id, {})["is_in_inventory"] = True
                states[ent.id]["current_scene_id"] = "INVENTORY"
                self.state.entity_states = states
                flag_modified(self.state, "entity_states")
                response = f"{ent.name} is already in your inventory."
            elif ent and self._is_item_take_locked(ent):
                response = f"{ent.name} is locked and cannot be taken right now."
            elif guard_reason is not None:
                response = guard_reason
            elif ent and ent.is_portable:
                # Move to inventory
                new_inv = list(self.avatar.inventory or [])
                item_dict = jsonable_encoder(
                    {c.name: getattr(ent, c.name) for c in ent.__table__.columns}
                )
                item_dict["is_in_inventory"] = True
                item_dict["current_scene_id"] = "INVENTORY"
                new_inv.append(item_dict)
                self.avatar.inventory = new_inv

                # Update DB entity directly
                ent.is_in_inventory = True
                ent.current_scene_id = "INVENTORY"

                # Update session state instead of global entity
                states = dict(self.state.entity_states or {})
                if ent.id not in states:
                    states[ent.id] = {}
                states[ent.id]["is_in_inventory"] = True
                states[ent.id]["current_scene_id"] = "INVENTORY"
                self.state.entity_states = states
                flag_modified(self.state, "entity_states")
                await detach_carried_items(self.db, self.state, [ent.id])
                response = f"Added {ent.name} to your inventory."
                await self._check_special_action_unlocks("FIND_ITEM", ent.id)

                pickup_meta = (
                    dict(ent.metadata_json or {}) if isinstance(ent.metadata_json, dict) else {}
                )
                if pickup_meta.get("on_pickup_script"):
                    script_msgs = await self.manager._execute_inline_script(
                        pickup_meta["on_pickup_script"], "on_pickup", ent.id
                    )
                    for sm in script_msgs:
                        role = getattr(sm, "role", "system")
                        yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(sm)})}\n\n"
                if pickup_meta.get("on_pickup_text"):
                    await self._save_chat_message("system", pickup_meta["on_pickup_text"])
                    yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': pickup_meta['on_pickup_text']})}\n\n"

                pickup_cfg = pickup_meta.get("pickup_trigger")
                if isinstance(pickup_cfg, dict):
                    pickup_mode = str(pickup_cfg.get("mode") or "silent").strip().lower()
                    if pickup_mode in {"narration", "turn"}:
                        self.pending_pickup_trigger = {
                            "mode": pickup_mode,
                            "cue": str(pickup_cfg.get("cue") or "").strip(),
                            "item_name": ent.name,
                            "item_id": ent.id,
                        }
            else:
                response = "You cannot take that."

        elif response.startswith("[TRIGGER_WALKTHROUGH_REVEAL]"):
            response = await reveal_current_walkthrough(self)

        if response.startswith("[TRIGGER_DROP]"):
            item_name = response[14:].strip()
            if not item_name:
                response = "Usage: /drop <item name>"
            else:
                # Find item in inventory
                item_idx = -1
                for idx, item in enumerate(self.avatar.inventory or []):
                    if isinstance(item, dict) and item.get("name", "").lower() == item_name.lower():
                        item_idx = idx
                        break

                if item_idx == -1:
                    response = f"You don't have '{item_name}' in your inventory."
                else:
                    candidate_drop = self.avatar.inventory[item_idx]
                    drop_ok, drop_reason = await check_item_action_guard(
                        self.manager, candidate_drop, "drop"
                    )
                    if not drop_ok:
                        response = drop_reason or f"{candidate_drop.get('name')} cannot be dropped."
                        item_idx = -1
                if item_idx != -1:
                    new_inventory = list(self.avatar.inventory)
                    dropped_item = new_inventory.pop(item_idx)
                    self.avatar.inventory = new_inventory

                    # Spawn in scene
                    await self._spawn_scene_item(dropped_item)
                    response = f"You dropped {dropped_item.get('name')}."

                    drop_meta = dict(dropped_item.get("metadata_json") or {})
                    dropped_id = dropped_item.get("id")
                    adv_id = (
                        getattr(self.manager.adventure, "id", None)
                        if hasattr(self.manager, "adventure") and self.manager.adventure
                        else (
                            getattr(self.avatar, "template_id", None)
                            or getattr(self.state, "template_id", None)
                        )
                    )
                    if (
                        dropped_id
                        and adv_id
                        and (
                            not drop_meta.get("on_drop_script")
                            and not drop_meta.get("on_drop_text")
                        )
                    ):
                        ent_res = await self.db.execute(
                            select(WorldEntity)
                            .where(
                                func.upper(WorldEntity.id) == str(dropped_id).strip().upper(),
                                or_(
                                    WorldEntity.session_id == self.game_id,
                                    and_(
                                        WorldEntity.template_id == adv_id,
                                        WorldEntity.session_id.is_(None),
                                    ),
                                ),
                            )
                            .order_by(WorldEntity.session_id.desc().nulls_last())
                        )
                        db_ent = ent_res.scalars().first()
                        if db_ent and db_ent.metadata_json:
                            for k, v in db_ent.metadata_json.items():
                                if k not in drop_meta:
                                    drop_meta[k] = v

                    if drop_meta.get("on_drop_script") and dropped_id:
                        script_msgs = await self.manager._execute_inline_script(
                            drop_meta["on_drop_script"], "on_drop", str(dropped_id)
                        )
                        for sm in script_msgs:
                            role = getattr(sm, "role", "system")
                            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(sm)})}\n\n"
                    if drop_meta.get("on_drop_text"):
                        await self._save_chat_message("system", drop_meta["on_drop_text"])
                        yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': drop_meta['on_drop_text']})}\n\n"

        if response.startswith("[TRIGGER_OPEN]"):
            container_hint = response.replace("[TRIGGER_OPEN]", "").strip()
            if not container_hint:
                response = "Usage: /open <container>"
            else:
                scene_container, inventory_container, _ = await self._resolve_container_target(
                    container_hint
                )
                container_name = (
                    (scene_container.name if scene_container else inventory_container.get("name"))
                    if (scene_container or inventory_container)
                    else None
                )
                if not container_name:
                    response = f"No container named '{container_hint}' was found."
                else:
                    is_locked = self._is_container_locked(scene_container, inventory_container)
                    if is_locked:
                        response = f"{container_name} is locked."
                    else:
                        container_inventory = await self._get_container_inventory(
                            scene_container, inventory_container
                        )
                        response = f"{container_name} contains {len(container_inventory)} item(s)."

        if response.startswith("[TRIGGER_SWITCH]"):
            switch_args = response.replace("[TRIGGER_SWITCH]", "").strip()
            response = await self._execute_switch_command(switch_args)

        if response.startswith("[TRIGGER_CONTAINER_TAKE_ALL]"):
            container_hint = response.replace("[TRIGGER_CONTAINER_TAKE_ALL]", "").strip()
            if not container_hint:
                response = "Usage: /container_take_all <container>"
            else:
                (
                    scene_container,
                    inventory_container,
                    inventory_idx,
                ) = await self._resolve_container_target(container_hint)
                container_name = (
                    (scene_container.name if scene_container else inventory_container.get("name"))
                    if (scene_container or inventory_container)
                    else None
                )
                if not container_name:
                    response = f"No container named '{container_hint}' was found."
                else:
                    is_locked = self._is_container_locked(scene_container, inventory_container)
                    if is_locked:
                        response = f"{container_name} is locked."
                    else:
                        raw_items = await self._get_container_inventory(
                            scene_container, inventory_container
                        )
                        normalized_items = await self._normalize_container_items(raw_items)
                        if not normalized_items:
                            response = f"{container_name} is empty."
                        else:
                            unlocked_items = [
                                item
                                for item in normalized_items
                                if not self._is_item_take_locked(item)
                            ]
                            locked_items = [
                                item for item in normalized_items if self._is_item_take_locked(item)
                            ]
                            # Stale entries of items already carried are dropped, not copied.
                            carried = carried_ids(self.avatar.inventory)
                            unlocked_items = [
                                item for item in unlocked_items if entry_id(item) not in carried
                            ]
                            unlocked_items, guard_blocked_msgs = await split_guarded_items(
                                self.manager, unlocked_items, "pickup"
                            )
                            guarded_items = [
                                item
                                for item in normalized_items
                                if not self._is_item_take_locked(item)
                                and entry_id(item) not in carried
                                and item not in unlocked_items
                            ]
                            kept_items = [*locked_items, *guarded_items]
                            if not unlocked_items:
                                await self._set_container_inventory(
                                    scene_container,
                                    inventory_container,
                                    inventory_idx,
                                    kept_items,
                                )
                                if guard_blocked_msgs:
                                    response = " ".join(guard_blocked_msgs)
                                else:
                                    response = (
                                        f"All items in {container_name} are locked."
                                        if locked_items
                                        else f"{container_name} is empty."
                                    )
                            else:
                                new_inventory = list(self.avatar.inventory or [])
                                for item in unlocked_items:
                                    new_inventory.append(item)
                                    await self._move_container_item_to_inventory(item)
                                self.avatar.inventory = new_inventory
                                await self._set_container_inventory(
                                    scene_container,
                                    inventory_container,
                                    inventory_idx,
                                    kept_items,
                                )
                                self.pending_container_remove_trigger = (
                                    scene_container or inventory_container,
                                    unlocked_items,
                                )
                                response = (
                                    f"You take {len(unlocked_items)} item(s) from {container_name}."
                                )
                                if guard_blocked_msgs:
                                    response = f"{response} {' '.join(guard_blocked_msgs)}"

        if response.startswith("[TRIGGER_SAVE]"):
            # Written by process_turn before the final event, with a system message.
            label = response.replace("[TRIGGER_SAVE]", "").strip()
            self._queue_checkpoint(REASON_MANUAL_SAVE, label=label)
            response = ""

        if response.startswith("[TRIGGER_CONTAINER_PUT_ITEMS]"):
            put_args = response.replace("[TRIGGER_CONTAINER_PUT_ITEMS]", "").strip()
            for role, content in await put_items_into_container(self, put_args):
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"
            response = ""

        if response.startswith("[TRIGGER_GIVE_ITEMS]"):
            give_args = response.replace("[TRIGGER_GIVE_ITEMS]", "").strip()
            outcome = await give_items_to_npc(self.manager, give_args)
            for role, content in outcome.events:
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"
            self.pending_reaction_prompt = outcome.reaction_prompt
            response = ""

        for tag, party_command in _PARTY_REACTION_TAGS.items():
            if not response.startswith(tag):
                continue
            outcome = await party_command(self.manager, response.replace(tag, "", 1).strip())
            for role, content in outcome.events:
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"
            self.pending_reaction_prompt = outcome.reaction_prompt
            response = ""

        for tag, direction in _COMPANION_TRANSFER_TAGS.items():
            if not response.startswith(tag):
                continue
            item_args = response.replace(tag, "").strip()
            for role, content in await transfer_companion_items(self.manager, direction, item_args):
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"
            response = ""

        for tag, loadout_handler in _COMPANION_LOADOUT_TAGS.items():
            if not response.startswith(tag):
                continue
            loadout_args = response.replace(tag, "").strip()
            for role, content in await loadout_handler(self.manager, loadout_args):
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"
            response = ""

        if response.startswith("[TRIGGER_CONTAINER_TAKE_ITEM]"):
            take_args = response.replace("[TRIGGER_CONTAINER_TAKE_ITEM]", "").strip()
            response = await self._take_single_container_item(take_args)

        if response.startswith("[TRIGGER_CONTAINER_DROP_SCENE]"):
            container_hint = response.replace("[TRIGGER_CONTAINER_DROP_SCENE]", "").strip()
            if not container_hint:
                response = "Usage: /container_drop_scene <container>"
            else:
                (
                    scene_container,
                    inventory_container,
                    inventory_idx,
                ) = await self._resolve_container_target(container_hint)
                container_name = (
                    (scene_container.name if scene_container else inventory_container.get("name"))
                    if (scene_container or inventory_container)
                    else None
                )
                if not container_name:
                    response = f"No container named '{container_hint}' was found."
                else:
                    is_locked = self._is_container_locked(scene_container, inventory_container)
                    if is_locked:
                        response = f"{container_name} is locked."
                    else:
                        raw_items = await self._get_container_inventory(
                            scene_container, inventory_container
                        )
                        normalized_items = await self._normalize_container_items(raw_items)
                        if not normalized_items:
                            response = f"{container_name} is empty."
                        else:
                            unlocked_items = [
                                item
                                for item in normalized_items
                                if not self._is_item_take_locked(item)
                            ]
                            locked_items = [
                                item for item in normalized_items if self._is_item_take_locked(item)
                            ]
                            if not unlocked_items:
                                response = f"All items in {container_name} are locked."
                            else:
                                for item in unlocked_items:
                                    moved = await self._move_container_item_to_scene(item)
                                    if not moved:
                                        await self._spawn_scene_item(item)
                                await self._set_container_inventory(
                                    scene_container,
                                    inventory_container,
                                    inventory_idx,
                                    locked_items,
                                )
                                self.pending_container_remove_trigger = (
                                    scene_container or inventory_container,
                                    unlocked_items,
                                )
                                response = f"You drop {len(unlocked_items)} item(s) from {container_name} into the scene."

        if response.startswith("[TRIGGER_EQUIP]"):
            parts = response.replace("[TRIGGER_EQUIP]", "").strip().split("|", 1)
            item_id = parts[0].strip() if len(parts) > 0 else ""
            msg = parts[1].strip() if len(parts) > 1 else response

            if item_id and item_id != "None":
                ent_res = await self.db.execute(
                    select(WorldEntity).where(
                        WorldEntity.id == item_id, WorldEntity.session_id == self.state.session_id
                    )
                )
                ent_obj = ent_res.scalars().first()
                if ent_obj:
                    meta = dict(ent_obj.metadata_json or {})
                    if meta.get("on_equip_script"):
                        msgs = await self.manager._execute_inline_script(
                            meta["on_equip_script"], "on_equip", item_id
                        )
                        for m in msgs:
                            role = getattr(m, "role", "system")
                            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(m)})}\n\n"
                    if meta.get("on_equip_text"):
                        await self._save_chat_message("system", meta["on_equip_text"])
                        yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': meta['on_equip_text']})}\n\n"
            response = msg

        if response.startswith("[TRIGGER_UNEQUIP]"):
            parts = response.replace("[TRIGGER_UNEQUIP]", "").strip().split("|", 1)
            item_id = parts[0].strip() if len(parts) > 0 else ""
            msg = parts[1].strip() if len(parts) > 1 else response

            if item_id and item_id != "None":
                ent_res = await self.db.execute(
                    select(WorldEntity).where(
                        WorldEntity.id == item_id, WorldEntity.session_id == self.state.session_id
                    )
                )
                ent_obj = ent_res.scalars().first()
                if ent_obj:
                    meta = dict(ent_obj.metadata_json or {})
                    if meta.get("on_unequip_script"):
                        msgs = await self.manager._execute_inline_script(
                            meta["on_unequip_script"], "on_unequip", item_id
                        )
                        for m in msgs:
                            role = getattr(m, "role", "system")
                            yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(m)})}\n\n"
                    if meta.get("on_unequip_text"):
                        await self._save_chat_message("system", meta["on_unequip_text"])
                        yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': meta['on_unequip_text']})}\n\n"
            response = msg

        if response.startswith("[TRIGGER_CRAFT]"):
            craft_args = response.replace("[TRIGGER_CRAFT]", "").strip()
            craft_msgs, applied_msgs = await self.manager.guardrails._craft_selected(craft_args)
            for craft_msg in craft_msgs:
                await self._save_chat_message("system", craft_msg)
            for craft_msg in [*craft_msgs, *applied_msgs]:
                yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': craft_msg})}\n\n"
            response = ""

        if response.startswith("[TRIGGER_CONSUME]"):
            item_name = response.replace("[TRIGGER_CONSUME]", "").strip()
            try:
                consume_res = await execute_protagonist_consume(self.manager, item_name)
                for extra_msg in consume_res.get("extra_messages") or []:
                    role = str(getattr(extra_msg, "role", "system"))
                    yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(extra_msg)})}\n\n"
                action_msg = consume_res["message"]
                await self._save_chat_message("system", action_msg)
                yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': action_msg})}\n\n"
            except ProtagonistDownError as goe:
                await end_or_respawn(self.manager, goe)
            response = ""

        # PERSIST AND YIELD RESPONSE (For all commands including equip/unequip)
        if response and not response.startswith("[TRIGGER_"):
            await self._save_chat_message("system", response)
            yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': response})}\n\n"

        if self.pending_switch_messages:
            for sw_msg in self.pending_switch_messages:
                role = str(getattr(sw_msg, "role", "system"))
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(sw_msg)})}\n\n"
            self.pending_switch_messages = []

        if self.pending_container_remove_trigger:
            rem_container, rem_items = self.pending_container_remove_trigger
            self.pending_container_remove_trigger = None
            for role, content in await run_container_items_removed_trigger(
                self, rem_container, rem_items
            ):
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': content})}\n\n"

        # Check sequence progress deterministically
        adv = getattr(self.manager, "adventure", None)
        script_context = None
        if hasattr(self, "manager") and hasattr(self.manager, "_build_script_context"):
            try:
                script_context = await self.manager._build_script_context()
            except Exception as exc:
                logger.warning("Could not build script context for sequence evaluation: %s", exc)
        old_seq_id = self.state.active_sequence_id
        open_seq_id = open_sequence_id(self.state)
        seq_messages = AdventureLogic.evaluate_sequence_progress(
            adventure=adv,
            state=self.state,
            avatar=self.avatar,
            script_context=script_context,
        )
        if seq_messages:
            for seq_msg in seq_messages:
                await self._save_chat_message("system", seq_msg)
                yield f"event: system\ndata: {json.dumps({'role': 'system', 'content': seq_msg})}\n\n"
            new_seq_id = self.state.active_sequence_id
            hook_msgs = await run_sequence_transition_hooks(
                self.manager,
                self._save_chat_message,
                adv,
                completed_since(self.state, open_seq_id),
                new_seq_id,
            )
            for hm in hook_msgs:
                role = getattr(hm, "role", "system")
                yield f"event: {role}\ndata: {json.dumps({'role': role, 'content': str(hm)})}\n\n"
            if new_seq_id != old_seq_id:
                self.pending_sequence_intro = build_sequence_intro(adv, new_seq_id)

        await self.db.commit()
        if (
            self.pending_pickup_trigger
            or self.pending_sequence_intro
            or self.pending_reaction_prompt
        ):
            # Caller chains an LLM pass, which emits the final event itself.
            return
        final_data = jsonable_encoder(
            {
                "sheet": await AdventureLogic.build_sheet_snapshot(
                    self.avatar, self.state, self.db
                ),
                "entities": await AdventureLogic.build_session_entities(self.db, self.state),
                "combat": AdventureLogic.get_combat_snapshot(self.state),
                "active_sequence": AdventureLogic.resolve_active_sequence(adv, self.state),
                **self._build_prompt_suggestions_payload(),
                **self._build_terminal_flags_payload(),
            }
        )
        yield f"event: final\ndata: {json.dumps(final_data)}\n\n"
        self.stop_requested = True  # Stop after direct slash response

    async def _resolve_container_target(
        self, hint: str
    ) -> tuple[WorldEntity | None, dict[str, Any] | None, int | None]:
        normalized_hint = (hint or "").strip().lower()
        if not normalized_hint:
            return None, None, None

        ent_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id,
                WorldEntity.current_scene_id == self.state.current_scene_id,
                WorldEntity.entity_type == "OBJECT",
                or_(
                    WorldEntity.id == hint,
                    WorldEntity.name == hint,
                ),
            )
        )
        scene_ent = ent_res.scalars().first()
        if scene_ent and str(scene_ent.item_type or "").upper() in {
            "CONTAINER",
            "CONTAINER_SWITCH",
        }:
            return scene_ent, None, None

        for idx, inv_item in enumerate(self.avatar.inventory or []):
            if not self._is_container_item(inv_item):
                continue
            item_id = str(inv_item.get("id") or "").strip().lower()
            item_name = str(inv_item.get("name") or "").strip().lower()
            if normalized_hint in {item_id, item_name}:
                return None, dict(inv_item), idx

        return None, None, None

    async def _get_container_inventory(
        self, scene_container: WorldEntity | None, inventory_container: dict[str, Any] | None
    ) -> list[Any]:
        if scene_container:
            states = dict(self.state.entity_states or {})
            state_inv = (states.get(scene_container.id) or {}).get("inventory")
            if isinstance(state_inv, list):
                return list(state_inv)
            return list(scene_container.inventory or [])

        if inventory_container:
            return list(inventory_container.get("inventory") or [])

        return []

    async def _normalize_container_item_ref(self, item_ref: Any) -> dict[str, Any] | None:
        if isinstance(item_ref, dict):
            return dict(item_ref)

        if isinstance(item_ref, str) and item_ref.strip():
            item_id = item_ref.strip()
            ent_res = await self.db.execute(
                select(WorldEntity).where(
                    WorldEntity.session_id == self.game_id,
                    WorldEntity.id == item_id,
                )
            )
            ent = ent_res.scalars().first()
            if ent:
                item_data = jsonable_encoder(
                    {c.name: getattr(ent, c.name) for c in ent.__table__.columns}
                )
                metadata = dict(ent.metadata_json or {})
                for key in [
                    "hp_change",
                    "mana_change",
                    "stamina_change",
                    "stat_modifier_strength",
                    "stat_modifier_dexterity",
                    "stat_modifier_intelligence",
                    "stat_modifier_wisdom",
                    "stat_modifier_charisma",
                    "stat_modifier_armor_class",
                ]:
                    if key not in item_data and key in metadata:
                        item_data[key] = metadata[key]
                return item_data

            return {"id": item_id, "name": item_id}

        return None

    async def _normalize_container_items(self, raw_items: list[Any]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for item in raw_items or []:
            normalized_item = await self._normalize_container_item_ref(item)
            if normalized_item:
                normalized.append(normalized_item)
        return normalized

    async def _move_container_item_to_inventory(self, item: dict[str, Any]) -> None:
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            return

        ent_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id,
                WorldEntity.id == item_id,
            )
        )
        ent = ent_res.scalars().first()
        if ent:
            ent.is_in_inventory = True
            ent.current_scene_id = "INVENTORY"
            ent.is_hidden = False

        states = dict(self.state.entity_states or {})
        if item_id not in states:
            states[item_id] = {}
        states[item_id]["is_in_inventory"] = True
        states[item_id]["current_scene_id"] = "INVENTORY"
        states[item_id]["is_hidden"] = False
        self.state.entity_states = states
        flag_modified(self.state, "entity_states")

    async def _move_container_item_to_scene(self, item: dict[str, Any]) -> bool:
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            return False

        ent_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id,
                WorldEntity.id == item_id,
            )
        )
        ent = ent_res.scalars().first()
        if not ent:
            return False

        ent.is_in_inventory = False
        ent.current_scene_id = self.state.current_scene_id
        ent.is_hidden = False

        states = dict(self.state.entity_states or {})
        if item_id not in states:
            states[item_id] = {}
        states[item_id]["is_in_inventory"] = False
        states[item_id]["current_scene_id"] = self.state.current_scene_id
        states[item_id]["is_hidden"] = False
        self.state.entity_states = states
        flag_modified(self.state, "entity_states")
        return True

    async def _clear_container_inventory(
        self,
        scene_container: WorldEntity | None,
        inventory_container: dict[str, Any] | None,
        inventory_idx: int | None,
    ) -> None:
        await self._set_container_inventory(scene_container, inventory_container, inventory_idx, [])

    async def _take_single_container_item(self, args: str) -> str:
        """Handle `/container_take_item <container> | <item id or name>`."""
        container_hint, _, item_hint = (part.strip() for part in args.partition("|"))
        if not container_hint or not item_hint:
            return "Usage: /container_take_item <container> | <item>"

        scene_container, inventory_container, inventory_idx = await self._resolve_container_target(
            container_hint
        )
        source = scene_container or inventory_container
        if not source:
            return f"No container named '{container_hint}' was found."
        container_name = (
            scene_container.name if scene_container else inventory_container.get("name")
        )
        if self._is_container_locked(scene_container, inventory_container):
            return f"{container_name} is locked."

        raw_items = await self._get_container_inventory(scene_container, inventory_container)
        wanted = item_hint.lower()
        match_idx = None
        match_item: dict[str, Any] | None = None
        for idx, raw in enumerate(raw_items):
            normalized = await self._normalize_container_item_ref(raw)
            if not normalized:
                continue
            candidates = {str(normalized.get(k) or "").lower() for k in ("id", "name")}
            if wanted in candidates:
                match_idx, match_item = idx, normalized
                break
        if match_idx is None or match_item is None:
            return f"{container_name} does not contain '{item_hint}'."
        if self._is_item_take_locked(match_item):
            return f"{match_item.get('name') or item_hint} is locked and cannot be taken right now."
        guard_ok, guard_reason = await check_item_action_guard(self.manager, match_item, "pickup")
        if not guard_ok:
            return guard_reason or f"{match_item.get('name') or item_hint} cannot be picked up."
        remaining = [raw for idx, raw in enumerate(raw_items) if idx != match_idx]
        if entry_id(match_item) in carried_ids(self.avatar.inventory):
            # A stale entry: the item already left this container.
            await self._set_container_inventory(
                scene_container, inventory_container, inventory_idx, remaining
            )
            return f"{match_item.get('name') or item_hint} is already in your inventory."

        await self._move_container_item_to_inventory(match_item)
        self.avatar.inventory = [*(self.avatar.inventory or []), match_item]
        await self._set_container_inventory(
            scene_container, inventory_container, inventory_idx, remaining
        )
        self.pending_container_remove_trigger = (
            scene_container or inventory_container,
            [match_item],
        )
        return f"You take {match_item.get('name') or item_hint} from {container_name}."

    async def _set_container_inventory(
        self,
        scene_container: WorldEntity | None,
        inventory_container: dict[str, Any] | None,
        inventory_idx: int | None,
        items: list[Any],
    ) -> None:
        if scene_container:
            scene_container.inventory = list(items)
            self.db.add(scene_container)

            states = dict(self.state.entity_states or {})
            if scene_container.id not in states:
                states[scene_container.id] = {}
            states[scene_container.id]["inventory"] = list(items)
            self.state.entity_states = states
            flag_modified(self.state, "entity_states")

        if inventory_container is not None and inventory_idx is not None:
            updated_inventory = list(self.avatar.inventory or [])
            if 0 <= inventory_idx < len(updated_inventory) and isinstance(
                updated_inventory[inventory_idx], dict
            ):
                updated_container = dict(updated_inventory[inventory_idx])
                updated_container["inventory"] = list(items)
                updated_inventory[inventory_idx] = updated_container
                self.avatar.inventory = updated_inventory
