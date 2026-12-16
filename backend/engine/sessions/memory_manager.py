import json
import logging
from typing import Any, Optional

from backend.core import prompts
from backend.core.content_rules import content_rules_block
from backend.engine.interaction import location_context
from backend.engine.rules.stat_aggregator import calculate_total_stats
from backend.engine.rules.status_effect_runtime import effect_label_of
from backend.engine.time.adapter import TimeFormatAdapter
from backend.models.avatar import Avatar

logger = logging.getLogger(__name__)


class MemoryManager:
    """
    Responsible for generating the contextual prompt that is sent to the LLM.
    Implements a sliding window memory algorithm to limit tokens.
    """

    MAX_HISTORY_LENGTH = 12  # Reduced for lower turn latency while keeping short-term context
    INVENTORY_CORE_FIELDS = {
        "id",
        "name",
        "item_type",
        "wearable_slots",
        "hp_change",
        "mana_change",
        "stamina_change",
        "stat_modifier_strength",
        "stat_modifier_dexterity",
        "stat_modifier_intelligence",
        "stat_modifier_wisdom",
        "stat_modifier_charisma",
        "stat_modifier_armor_class",
    }

    @staticmethod
    def _is_meaningful(value: object) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, (list, dict)):
            return bool(value)
        return True

    @staticmethod
    def _compact_json(payload: object) -> str:
        return json.dumps(payload, separators=(",", ":"))

    @staticmethod
    def _prune_payload(data: dict) -> dict:
        return {k: v for k, v in data.items() if MemoryManager._is_meaningful(v)}

    @staticmethod
    def _project_inventory_item(item: object) -> object:
        if not isinstance(item, dict):
            return item
        projected = {}
        for key, value in item.items():
            if key not in MemoryManager.INVENTORY_CORE_FIELDS:
                continue
            if not MemoryManager._is_meaningful(value):
                continue
            if (
                key.startswith("stat_modifier_")
                or key in ("hp_change", "mana_change", "stamina_change")
            ) and value == 0:
                continue
            projected[key] = value
        return (
            projected
            if projected
            else {"name": item.get("name") or item.get("id") or "Unknown Item"}
        )

    @staticmethod
    def _project_equipment(equipment: object) -> dict:
        if not isinstance(equipment, dict):
            return {}
        projected_eq: dict[str, Any] = {}
        for slot, item in equipment.items():
            if not item:
                continue
            if isinstance(item, dict):
                projected_eq[slot] = MemoryManager._project_inventory_item(item)
            elif isinstance(item, str) and item.strip():
                projected_eq[slot] = {"name": item.strip()}
        return projected_eq

    @staticmethod
    def _build_location_context(
        current_scene=None, entities=None, exits=None, detail_level: str = "full"
    ) -> str:
        return location_context.build_location_context(current_scene, entities, exits, detail_level)

    @staticmethod
    def _build_hidden_entities_context(
        hidden_entities: Optional[list] = None, for_narration: bool = False
    ) -> str:
        return location_context.build_hidden_entities_context(
            hidden_entities, for_narration=for_narration
        )

    @staticmethod
    def _build_world_npcs_context(
        other_npcs: Optional[list] = None, scene_map: Optional[dict[str, str]] = None
    ) -> str:
        return location_context.build_world_npcs_context(other_npcs, scene_map)

    @staticmethod
    def format_game_time(
        minutes: int | float, time_system: str = "calendar", time_config: Optional[dict] = None
    ) -> str:
        """Translates internal ticks into a formatted string based on the system (calendar, relative, units, custom_units)."""
        return TimeFormatAdapter.format_ticks(
            minutes, time_system=time_system, time_config=time_config
        )

    @staticmethod
    def build_static_prompt(
        world_context: str,
        plot: Optional[str] = None,
        rules: Optional[str] = None,
        walkthrough: Optional[str] = None,
        completed_condition: Optional[str] = None,
        gameover_condition: Optional[str] = None,
        is_adventure_generator: bool = False,
        age_rating: Optional[int] = None,
        content_guidelines: Optional[str] = None,
    ) -> str:
        """
        Builds the static GM system prompt (persona, adventure frame, core rules).
        It only changes on sequence changes, so it forms a cacheable prompt prefix.
        """
        static_prompt = prompts.GAME_MASTER_SYSTEM_PROMPT_TEMPLATE.format(
            plot=plot or "Explore and survive.",
            rules=rules or "Standard RPG rules apply.",
            walkthrough=walkthrough or "No specific walkthrough guidance available.",
            completed_condition=completed_condition or "No specific win condition set.",
            gameover_condition=gameover_condition or "No specific game over condition set.",
            world_context=world_context,
        )
        static_prompt += content_rules_block(age_rating, content_guidelines)
        if is_adventure_generator:
            static_prompt += prompts.ADVENTURE_GENERATOR_INSTRUCTIONS
        return static_prompt

    @staticmethod
    def build_character_sheet(
        avatar: Avatar,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
    ) -> dict:
        projected_effects = [
            (
                f"{effect_label_of(e, status_catalog)} (x{int(e.get('stacks', 1) or 1)})"
                if isinstance(e, dict) and int(e.get("stacks", 1) or 1) > 1
                else effect_label_of(e, status_catalog)
            )
            for e in (avatar.status_effects or [])
        ]
        character_sheet = {
            "name": avatar.name,
            "role": getattr(avatar, "role", None),
            "description": getattr(avatar, "description", None),
            "hp": avatar.hp,
            "stamina": avatar.stamina,
            "mana": avatar.mana,
            "stats": calculate_total_stats(avatar, status_catalog=status_catalog),
            "equipment": MemoryManager._project_equipment(avatar.equipment),
            "inventory": [
                MemoryManager._project_inventory_item(i) for i in (avatar.inventory or [])
            ],
            "status_effects": projected_effects,
        }
        return MemoryManager._prune_payload(character_sheet)

    @staticmethod
    def build_state_block(
        avatar: Avatar,
        current_scene=None,
        entities=None,
        exits=None,
        in_game_time: int = 0,
        time_system: str = "calendar",
        time_config: Optional[dict] = None,
        location_detail_level: str = "full",
        other_npcs: Optional[list] = None,
        scene_map: Optional[dict[str, str]] = None,
        hidden_entities: Optional[list] = None,
        region: str = "",
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
    ) -> str:
        """
        Builds the volatile CURRENT STATE block (time, location, NPCs, character sheet).
        It belongs in the latest user message so the system prompt stays cacheable.
        """
        return prompts.GM_STATE_BLOCK_TEMPLATE.format(
            time_str=MemoryManager.format_game_time(
                in_game_time, time_system=time_system, time_config=time_config
            ),
            location_context=location_context.build_location_context(
                current_scene, entities, exits, location_detail_level, region=region
            ),
            world_npcs_context=location_context.build_world_npcs_context(other_npcs, scene_map),
            hidden_entities_context=location_context.build_hidden_entities_context(
                hidden_entities, for_narration=location_detail_level == "full"
            ),
            sheet_json=MemoryManager._compact_json(
                MemoryManager.build_character_sheet(avatar, status_catalog=status_catalog)
            ),
        )

    @staticmethod
    def build_system_prompt(
        avatar: Avatar,
        world_context: str,
        current_scene=None,
        entities=None,
        exits=None,
        in_game_time: int = 0,
        awards: Optional[list[dict]] = None,
        plot: Optional[str] = None,
        rules: Optional[str] = None,
        walkthrough: Optional[str] = None,
        completed_condition: Optional[str] = None,
        gameover_condition: Optional[str] = None,
        time_system: str = "calendar",
        time_config: Optional[dict] = None,
        is_adventure_generator: bool = False,
        age_rating: Optional[int] = None,
        location_detail_level: str = "full",
        other_npcs: Optional[list] = None,
        scene_map: Optional[dict[str, str]] = None,
        hidden_entities: Optional[list] = None,
    ) -> str:
        """
        Builds a single self-contained system prompt (static part + CURRENT STATE).
        Used by single-shot callers; the turn pipeline uses the split builders instead.
        """
        _ = awards
        static_prompt = MemoryManager.build_static_prompt(
            world_context,
            plot=plot,
            rules=rules,
            walkthrough=walkthrough,
            completed_condition=completed_condition,
            gameover_condition=gameover_condition,
            is_adventure_generator=is_adventure_generator,
            age_rating=age_rating,
        )
        state_block = MemoryManager.build_state_block(
            avatar,
            current_scene=current_scene,
            entities=entities,
            exits=exits,
            in_game_time=in_game_time,
            time_system=time_system,
            time_config=time_config,
            location_detail_level=location_detail_level,
            other_npcs=other_npcs,
            scene_map=scene_map,
            hidden_entities=hidden_entities,
        )
        return f"{static_prompt}\n\n{state_block}"

    @staticmethod
    def build_context(
        avatar: Avatar,
        world_context: str,
        recent_history: list[dict],
        **kwargs: Any,
    ) -> list[dict]:
        """
        Combines the System Prompt with the sliding window of history and structured world state.
        """
        sys_prompt = MemoryManager.build_system_prompt(avatar, world_context, **kwargs)
        messages = [{"role": "system", "content": sys_prompt}]
        messages.extend(recent_history[-MemoryManager.MAX_HISTORY_LENGTH :])
        return messages
