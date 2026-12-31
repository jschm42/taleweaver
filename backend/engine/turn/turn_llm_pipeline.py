from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.orm.attributes import flag_modified

from backend.core import prompts
from backend.core.llm_logger import log_structured_event
from backend.engine.attitudes.core import attitudes_enabled, seed_attitudes
from backend.engine.attitudes.prompt import attitude_prompt_block
from backend.engine.conversations.relations import relations_prompt_block
from backend.engine.features.content import flags_from_models
from backend.engine.features.rules import (
    are_item_resources_enabled,
    are_routines_enabled,
    disabled_feature_ids,
)
from backend.engine.features.settings import disabled_pass1_fields, feature_enabled
from backend.engine.interaction.exit_access_flow import mark_closed_exits
from backend.engine.interaction.llm_intents import MechanicsIntent, mechanics_intent_for
from backend.engine.party.party_prompt import companion_prompt_block
from backend.engine.rules.ability_prompt import ABILITY_SHORT, mechanics_detail
from backend.engine.rules.container_contents import contained_item_ids
from backend.engine.rules.crafting_recipes import is_recipe
from backend.engine.rules.game_clock import (
    get_elapsed_ticks,
    gm_time_allowed,
    read_clock,
    session_moment,
)
from backend.engine.rules.npc_memory import npc_memory_prompt_block
from backend.engine.rules.npc_routine_prompt import routines_prompt_block
from backend.engine.rules.npc_routines import routine_of
from backend.engine.rules.soft_rules import (
    build_soft_rules_prompt_block,
    fired_counts,
    has_open_soft_rules,
    sequence_soft_rules,
)
from backend.engine.rules.status_effect_presenter import status_effects_prompt_block
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.sessions.session_day_phase import session_day_phase
from backend.engine.time.adapter import gm_time_scale_note
from backend.engine.turn.authored_check_flow import authored_check_blocks
from backend.engine.turn.gm_context import build_gm_static_context
from backend.engine.turn.npc_routine_flow import follows_routine
from backend.engine.turn.turn_context_helpers import (
    TECHNICAL_TURN_INSTRUCTION,
    apply_entity_overrides,
    bable_fish_instruction,
    orient_exits,
    resolve_model_settings,
)
from backend.engine.turn.unlock_rules_prompt import build_unlock_rules_prompt_block
from backend.engine.world.sections import region_line
from backend.models.chat import ChatMessage
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

logger = logging.getLogger(__name__)


# Only the tail of the chat log is needed for Pass 1 context and generator tool intents;
# Pass 2 loads its own memory window.
RECENT_HISTORY_LIMIT = 12


@dataclass
class TurnLlmContext:
    history: list[dict[str, str]]
    entities: list[WorldEntity]
    all_entities: list[WorldEntity]
    exits: list[WorldExit]
    all_scenes: list[WorldScene]
    global_unlock_rules_prompt_block: str
    # Static prompt prefixes (stable between scene/sequence changes -> prompt-cache friendly)
    mechanics_static_prompt: str
    narration_static_prompt: str
    # Volatile CURRENT STATE blocks (sent in the latest user message)
    mechanics_state_block: str
    narration_state_block: str
    mechanics_awards: list[dict]
    small_model_provider: str
    complex_model_provider: str
    small_model: str
    complex_model: str
    generator_model_provider: str = "openai"
    generator_model: str = "gpt-4o"
    compression_model_provider: str = "openai"
    compression_model: str = ""
    compression_max_tokens: int = 4096
    # Pass 1 response schema without the fields of switched-off feature modules (#186).
    mechanics_intent_model: type[BaseModel] = MechanicsIntent
    # Feature module ids that do not apply to this turn (for composed rule texts, #187).
    disabled_features: frozenset[str] = frozenset()

    @property
    def mechanics_system_prompt(self) -> str:
        """Self-contained mechanics prompt (static + state) for single-shot callers."""
        return f"{self.mechanics_static_prompt}\n\n{self.mechanics_state_block}"


@dataclass
class _WorldSnapshot:
    current_scene: WorldScene | None
    all_entities: list[WorldEntity]
    exits: list[WorldExit]
    all_scenes: list[WorldScene]
    all_exits: list[WorldExit]


def _feature_content_flags(adventure: Any, world: _WorldSnapshot) -> dict[str, bool]:
    """Which feature modules have content in this adventure (the input of ``auto``)."""
    return flags_from_models(adventure, world.all_scenes, world.all_entities, world.all_exits)


class TurnLlmContextBuilder:
    """Builds the heavy LLM context and prompt prelude for one turn cycle."""

    def __init__(self, manager: Any):
        self.manager = manager

    async def _load_recent_history(self) -> list[dict[str, str]]:
        hist_res = await self.manager.db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == self.manager.state.session_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(RECENT_HISTORY_LIMIT)
        )
        return [
            {"role": m.role, "content": m.content} for m in reversed(list(hist_res.scalars().all()))
        ]

    async def _load_world(self) -> _WorldSnapshot:
        db = self.manager.db
        game_id = self.manager.game_id
        current_scene_id = self.manager.state.current_scene_id

        scene_res = await db.execute(
            select(WorldScene).where(
                WorldScene.id == current_scene_id, WorldScene.session_id == game_id
            )
        )
        ent_res = await db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == game_id, WorldEntity.is_in_inventory.is_(False)
            )
        )
        exit_res = await db.execute(
            select(WorldExit).where(
                WorldExit.session_id == game_id,
                or_(
                    WorldExit.from_scene_id == current_scene_id,
                    and_(
                        WorldExit.to_scene_id == current_scene_id,
                        WorldExit.exit_type == "bidirectional",
                    ),
                ),
            )
        )
        scenes_res = await db.execute(select(WorldScene).where(WorldScene.session_id == game_id))
        all_exits_res = await db.execute(select(WorldExit).where(WorldExit.session_id == game_id))

        all_entities = list(ent_res.scalars().all())
        apply_entity_overrides(all_entities, self.manager.state.entity_states or {})
        exits = orient_exits(list(exit_res.scalars().all()), current_scene_id)
        await mark_closed_exits(
            db, self.manager.state, exits, current_scene_id, self.manager.adventure
        )
        return _WorldSnapshot(
            current_scene=scene_res.scalars().first(),
            all_entities=all_entities,
            exits=exits,
            all_scenes=list(scenes_res.scalars().all()),
            all_exits=list(all_exits_res.scalars().all()),
        )

    def _partition_scene_entities(
        self, all_entities: list[WorldEntity]
    ) -> tuple[list[WorldEntity], list[WorldEntity]]:
        """Returns (visible, hidden) entities lying openly in the current scene.

        CONSTRUCTABLE recipes are meta items; the GM only sees their (hidden) results.
        """
        contained_ids = contained_item_ids(
            [{"item_type": e.item_type, "inventory": e.inventory} for e in all_entities]
        )
        scene_entities = [
            e
            for e in all_entities
            if e.current_scene_id == self.manager.state.current_scene_id
            and not getattr(e, "is_in_inventory", False)
            and str(e.id or "") not in contained_ids
            and not is_recipe(e)
        ]
        visible = [e for e in scene_entities if not getattr(e, "is_hidden", False)]
        hidden = [e for e in scene_entities if getattr(e, "is_hidden", False)]
        return visible, hidden

    async def _remember_scene_npcs(self, visible_entities: list[WorldEntity]) -> None:
        """Marks visible NPCs in the current scene as remembered in session state."""
        overrides = dict(self.manager.state.entity_states or {})
        state_modified = False
        for npc in (e for e in visible_entities if e.entity_type == "NPC"):
            if not isinstance(overrides.get(npc.id), dict):
                overrides[npc.id] = {}
            if overrides[npc.id].get("remembered"):
                continue
            overrides[npc.id]["remembered"] = True
            state_modified = True
        if state_modified:
            self.manager.state.entity_states = overrides
            flag_modified(self.manager.state, "entity_states")
            await self.manager.db.flush()

    def _seed_attitudes(self, all_entities: list[WorldEntity]) -> None:
        """Start attitudes of NPCs that joined the session later (dynamic scenes, new regions)."""
        states = dict(self.manager.state.entity_states or {})
        if attitudes_enabled(self.manager.adventure) and seed_attitudes(states, all_entities):
            self.manager.state.entity_states = states

    def _remembered_off_scene_npcs(self, all_entities: list[WorldEntity]) -> list[WorldEntity]:
        entity_states = self.manager.state.entity_states or {}
        return [
            e
            for e in all_entities
            if e.current_scene_id != self.manager.state.current_scene_id
            and e.entity_type == "NPC"
            and not getattr(e, "is_hidden", False)
            and entity_states.get(e.id, {}).get("remembered")
        ]

    def _build_static_prompt(self) -> str:
        adventure = self.manager.adventure
        gm = build_gm_static_context(adventure, self.manager.state)
        return MemoryManager.build_static_prompt(
            gm.premise,
            story_so_far=gm.story_so_far,
            chapter=gm.chapter,
            rules=gm.rules,
            walkthrough=gm.walkthrough,
            completed_condition=gm.completed_condition,
            gameover_condition=gm.gameover_condition,
            is_adventure_generator=adventure.is_adventure_generator,
            age_rating=getattr(adventure, "age_rating", None),
            content_guidelines=getattr(adventure, "content_guidelines", None),
        )

    def _build_state_blocks(
        self,
        world: _WorldSnapshot,
        visible: list[WorldEntity],
        hidden: list[WorldEntity],
        global_unlock_rules_prompt_block: str,
        user_msg: str,
        npc_memory_on: bool,
    ) -> tuple[str, str]:
        """Returns the (mechanics, narration) CURRENT STATE blocks."""
        state = self.manager.state
        adventure = self.manager.adventure
        status_catalog = get_status_catalog(adventure, state.entity_states)
        state_kwargs: dict[str, Any] = {
            "current_scene": world.current_scene,
            "entities": visible,
            "exits": world.exits,
            "in_game_time": state.in_game_time,
            "time_system": state.time_system or adventure.time_system or "calendar",
            "time_config": state.time_config or adventure.time_config,
            "scene_map": {s.id: s.label for s in world.all_scenes},
            "hidden_entities": hidden,
            # The world section (region) of the scene, for large worlds.
            "region": region_line(
                getattr(adventure, "world_sections", None),
                getattr(world.current_scene, "section_id", None),
            ),
            "status_catalog": status_catalog,
            "day_phase": session_day_phase(state, adventure),
            "entity_states": state.entity_states,
            "include_item_resources": are_item_resources_enabled(adventure),
        }
        mechanics_state_block = MemoryManager.build_state_block(
            self.manager.avatar,
            location_detail_level="concise",
            ability_detail=mechanics_detail(
                self.manager.avatar.stats, user_msg, self.manager._is_combat_active()
            ),
            other_npcs=self._remembered_off_scene_npcs(world.all_entities),
            **state_kwargs,
        )
        if not gm_time_allowed(read_clock(state.entity_states), adventure):
            mechanics_state_block += prompts.GM_TIME_LOCKED_NOTE
        else:
            mechanics_state_block += gm_time_scale_note(
                state_kwargs["time_system"], state_kwargs["time_config"]
            )
        # Keep off-scene NPC metadata out of narration context to avoid
        # unintended dialogue from NPCs that are not physically present.
        narration_state_block = MemoryManager.build_state_block(
            self.manager.avatar,
            location_detail_level="full",
            ability_detail=ABILITY_SHORT,
            other_npcs=None,
            **state_kwargs,
        )
        scene_labels = {str(s.id): str(s.label or s.id) for s in world.all_scenes}
        status_block = status_effects_prompt_block(
            self.manager.avatar.status_effects,
            status_catalog,
            get_elapsed_ticks(state),
            time_system=state_kwargs["time_system"],
            time_config=state_kwargs["time_config"],
        )
        if status_block:
            mechanics_state_block += f"\n\n{status_block}\n"
            narration_state_block += f"\n\n{status_block}\n"
        companion_args = (state.entity_states or {}, world.all_entities, state.current_scene_id)
        mechanics_state_block += companion_prompt_block(
            *companion_args, scene_labels, for_mechanics=True
        )
        narration_state_block += companion_prompt_block(
            *companion_args, scene_labels, for_mechanics=False
        )
        # Chat mode has no npc_memories field: it only narrates what earlier turns stored.
        # A switched-off NPC memory module sends neither the rules nor the facts.
        if npc_memory_on and adventure.strict_rules:
            mechanics_state_block += npc_memory_prompt_block(
                state.entity_states, visible, for_mechanics=True
            )
        if npc_memory_on:
            narration_state_block += npc_memory_prompt_block(
                state.entity_states, visible, for_mechanics=False
            )
        if attitudes_enabled(adventure):
            seen_by = (state.entity_states, visible)
            mechanics_state_block += attitude_prompt_block(*seen_by, for_mechanics=True)
            narration_state_block += attitude_prompt_block(*seen_by, for_mechanics=False)
        # How the present NPCs see each other, so their talk has direction.
        narration_state_block += relations_prompt_block(visible, state.entity_states)
        narration_state_block += self._routines_block(world, visible, scene_labels, user_msg)
        session_memory_block = (
            self.manager._build_gm_notes_prompt_block()
            + self.manager._build_compressed_history_prompt_block()
            + self.manager._build_world_memories_prompt_block(
                [str(e.id) for e in visible if str(e.entity_type or "").upper() == "NPC"]
            )
        )
        soft_rules_block = build_soft_rules_prompt_block(
            sequence_soft_rules(AdventureLogic.resolve_active_sequence(adventure, state)),
            fired_counts(state.entity_states),
        )
        return (
            mechanics_state_block
            + session_memory_block
            + global_unlock_rules_prompt_block
            + soft_rules_block,
            narration_state_block + session_memory_block,
        )

    def _routines_block(
        self,
        world: _WorldSnapshot,
        visible: list[WorldEntity],
        scene_labels: dict[str, str],
        user_msg: str,
    ) -> str:
        """What present NPCs do at this hour and where known absent ones usually are."""
        state, adventure = self.manager.state, self.manager.adventure
        if not are_routines_enabled(adventure):
            return ""
        moment = session_moment(state, adventure)
        states = state.entity_states or {}
        npcs = [
            e
            for e in world.all_entities
            if e.entity_type == "NPC" and routine_of(e.metadata_json) and follows_routine(states, e)
        ]
        if moment is None or not npcs:
            return ""
        return routines_prompt_block(
            npcs, visible, states, moment, get_elapsed_ticks(state), scene_labels, user_msg
        )

    async def build_context(self, user_msg: str, language: str | None) -> TurnLlmContext:
        db_start = time.perf_counter()
        history = await self._load_recent_history()
        world = await self._load_world()
        visible, hidden = self._partition_scene_entities(world.all_entities)
        await self._remember_scene_npcs(visible)
        self._seed_attitudes(world.all_entities)
        global_unlock_rules_prompt_block = build_unlock_rules_prompt_block(
            world.all_entities,
            world.all_exits,
            world.all_scenes,
            self.manager.state.entity_states or {},
            self.manager.state.current_scene_id,
        )
        db_duration = time.perf_counter() - db_start
        logger.debug("[Turn %s] LLM Context DB prep took %.4fs", self.manager.game_id, db_duration)

        static_prompt = self._build_static_prompt()
        adventure = self.manager.adventure
        flags = _feature_content_flags(adventure, world)
        npc_memory_on = feature_enabled(
            getattr(adventure, "features", None), "npc_memory", bool(flags.get("npc_memory"))
        )
        pass1_disabled = set(disabled_pass1_fields(getattr(adventure, "features", None), flags))
        active_sequence = AdventureLogic.resolve_active_sequence(adventure, self.manager.state)
        if not has_open_soft_rules(active_sequence, self.manager.state.entity_states):
            pass1_disabled.add("triggered_soft_rule_ids")
        disabled = disabled_feature_ids(adventure, flags)
        mechanics_state_block, narration_state_block = self._build_state_blocks(
            world, visible, hidden, global_unlock_rules_prompt_block, user_msg, npc_memory_on
        )
        authored = await authored_check_blocks(
            self.manager, world.current_scene, world.exits, visible, world.all_entities
        )
        mechanics_state_block += authored[0]
        narration_state_block += authored[1]
        if self.manager.open_checks:
            # Checks an author wrote always roll, also with the module switched off.
            pass1_disabled.discard("requested_skill_checks")
        pass1_model = mechanics_intent_for(frozenset(pass1_disabled))
        narration_static_prompt = static_prompt
        if language:
            logger.info(
                "[Turn %s] Bable Fish Active: Target Language = %s", self.manager.game_id, language
            )
            # Only the narration is player-facing; Pass 1 drafts stay in English.
            narration_static_prompt += bable_fish_instruction(language)
        if user_msg == "[EVALUATE STATE]":
            mechanics_state_block += TECHNICAL_TURN_INSTRUCTION
            narration_state_block += TECHNICAL_TURN_INSTRUCTION
        mechanics_awards = self.manager._build_mechanics_awards()

        log_structured_event(
            "gm.turn.pipeline.context",
            adventure_id=self.manager.adventure.id,
            game_id=self.manager.game_id,
            operation="chat_turn",
            phase="context",
            db_prep_ms=round(db_duration * 1000, 2),
            history_count=len(history),
            history_chars=sum(len(m.get("content") or "") for m in history),
            static_prompt_chars=len(static_prompt),
            mechanics_state_chars=len(mechanics_state_block),
            narration_state_chars=len(narration_state_block),
            entities_count=len(visible),
            exits_count=len(world.exits),
            mechanics_awards_count=len(mechanics_awards),
            strict_rules=bool(self.manager.adventure.strict_rules),
            is_adventure_generator=bool(self.manager.adventure.is_adventure_generator),
        )

        return TurnLlmContext(
            mechanics_intent_model=pass1_model,
            disabled_features=disabled,
            history=history,
            entities=visible,
            all_entities=world.all_entities,
            exits=world.exits,
            all_scenes=world.all_scenes,
            global_unlock_rules_prompt_block=global_unlock_rules_prompt_block,
            mechanics_static_prompt=static_prompt,
            narration_static_prompt=narration_static_prompt,
            mechanics_state_block=mechanics_state_block,
            narration_state_block=narration_state_block,
            mechanics_awards=mechanics_awards,
            **resolve_model_settings(self.manager.user.llm_settings or {}),
        )
