import json
import logging
from typing import Any, Optional

from backend.core import prompts
from backend.core.content_rules import content_rules_block
from backend.engine.characters.hero_profile import protagonist_persona
from backend.engine.interaction import location_context
from backend.engine.interaction.switch_service import SwitchService
from backend.engine.interaction.switch_states import has_switch_config, state_label
from backend.engine.rules.ability_prompt import ABILITY_FULL, sheet_stats
from backend.engine.rules.item_resources import effective_resource_view, format_resource_prompt
from backend.engine.rules.item_stacks import QUANTITY_KEY, has_item_stack, stack_quantity
from backend.engine.rules.stat_aggregator import calculate_total_stats
from backend.engine.rules.status_effect_runtime import effect_label_of
from backend.engine.time.adapter import TimeFormatAdapter
from backend.models.avatar import Avatar

logger = logging.getLogger(__name__)


def _state_with_label(switch_cfg: dict[str, Any], state: str) -> str:
    label = state_label(switch_cfg, state)
    return state if label == state else f'{state} "{label}"'


def _switch_prompt_fields(
    item: dict[str, Any], entity_states: dict[str, Any] | None, include_switch_states: bool
) -> dict[str, Any]:
    """Current state (and valid state IDs for Pass 1) for carried/equipped switch items."""
    if not has_switch_config(item):
        return {}
    switch_cfg = SwitchService.resolve_switch_config(item)
    states = [str(s).strip().upper() for s in (switch_cfg.get("states") or []) if str(s).strip()]
    override = (entity_states or {}).get(str(item.get("id") or ""))
    live_state = override.get("switch_state") if isinstance(override, dict) else None
    raw_state = (
        live_state
        or item.get("switch_state")
        or switch_cfg.get("initial_state")
        or (states[0] if states else "")
    )
    current = str(raw_state or "").strip().upper()
    if not current:
        return {}
    if not include_switch_states:
        return {"switch_state": _state_with_label(switch_cfg, current)}
    fields: dict[str, Any] = {"switch_state": current}
    if states:
        fields["switch_states"] = states
    return fields


def _resource_prompt_fields(
    item: dict[str, Any],
    entity_states: dict[str, Any] | None,
    include_item_resources: bool,
    inventory: object = None,
) -> dict[str, Any]:
    """Short resource summary (e.g. ``'Fuel 3/5'``) for carried/equipped items with resources."""
    if not include_item_resources:
        return {}
    view = effective_resource_view(item, entity_states, inventory)
    if view is None:
        return {}
    return {"resource": format_resource_prompt(view)}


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
    def _project_inventory_item(
        item: object,
        entity_states: Optional[dict[str, Any]] = None,
        include_switch_states: bool = False,
        include_item_resources: bool = True,
        inventory: object = None,
    ) -> object:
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
        projected.update(_switch_prompt_fields(item, entity_states, include_switch_states))
        projected.update(
            _resource_prompt_fields(item, entity_states, include_item_resources, inventory)
        )
        if has_item_stack(item):
            projected[QUANTITY_KEY] = stack_quantity(item, entity_states)
        return (
            projected
            if projected
            else {"name": item.get("name") or item.get("id") or "Unknown Item"}
        )

    @staticmethod
    def _project_equipment(
        equipment: object,
        entity_states: Optional[dict[str, Any]] = None,
        include_switch_states: bool = False,
        include_item_resources: bool = True,
        inventory: object = None,
    ) -> dict:
        if not isinstance(equipment, dict):
            return {}
        projected_eq: dict[str, Any] = {}
        for slot, item in equipment.items():
            if not item:
                continue
            if isinstance(item, dict):
                projected_eq[slot] = MemoryManager._project_inventory_item(
                    item,
                    entity_states=entity_states,
                    include_switch_states=include_switch_states,
                    include_item_resources=include_item_resources,
                    inventory=inventory,
                )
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
        premise: str,
        story_so_far: str = "",
        chapter: str = "",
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
        The texts come from ``engine/turn/gm_context.py`` (docs/specs/gm_context.md).
        """
        static_prompt = prompts.GAME_MASTER_SYSTEM_PROMPT_TEMPLATE.format(
            premise=premise or "Explore and survive.",
            story_so_far=story_so_far,
            chapter=chapter,
            rules=rules or "Standard RPG rules apply.",
            walkthrough=walkthrough or "No specific walkthrough guidance available.",
            completed_condition=completed_condition or "No specific win condition set.",
            gameover_condition=gameover_condition or "No specific game over condition set.",
        )
        static_prompt += content_rules_block(age_rating, content_guidelines)
        if is_adventure_generator:
            static_prompt += prompts.ADVENTURE_GENERATOR_INSTRUCTIONS
        return static_prompt

    @staticmethod
    def build_character_sheet(
        avatar: Avatar,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
        ability_detail: str = ABILITY_FULL,
        entity_states: Optional[dict[str, Any]] = None,
        include_switch_states: bool = False,
        include_item_resources: bool = True,
        include_persona: bool = False,
    ) -> dict:
        """The protagonist's sheet for a prompt; ``include_persona`` adds personality and goal."""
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
            **(protagonist_persona(avatar) if include_persona else {}),
            "hp": avatar.hp,
            "stamina": avatar.stamina,
            "mana": avatar.mana,
            "stats": sheet_stats(
                calculate_total_stats(avatar, status_catalog=status_catalog), ability_detail
            ),
            "equipment": MemoryManager._project_equipment(
                avatar.equipment,
                entity_states=entity_states,
                include_switch_states=include_switch_states,
                include_item_resources=include_item_resources,
                inventory=avatar.inventory,
            ),
            "inventory": [
                MemoryManager._project_inventory_item(
                    i,
                    entity_states=entity_states,
                    include_switch_states=include_switch_states,
                    include_item_resources=include_item_resources,
                    inventory=avatar.inventory,
                )
                for i in (avatar.inventory or [])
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
        ability_detail: str = ABILITY_FULL,
        day_phase: Optional[str] = None,
        entity_states: Optional[dict[str, Any]] = None,
        include_item_resources: bool = True,
    ) -> str:
        """
        Builds the volatile CURRENT STATE block (time, location, NPCs, character sheet).
        It belongs in the latest user message so the system prompt stays cacheable.
        """
        time_str = MemoryManager.format_game_time(
            in_game_time, time_system=time_system, time_config=time_config
        )
        return prompts.GM_STATE_BLOCK_TEMPLATE.format(
            time_str=f"{time_str} ({day_phase})" if day_phase else time_str,
            location_context=location_context.build_location_context(
                current_scene, entities, exits, location_detail_level, region=region
            ),
            world_npcs_context=location_context.build_world_npcs_context(other_npcs, scene_map),
            hidden_entities_context=location_context.build_hidden_entities_context(
                hidden_entities, for_narration=location_detail_level == "full"
            ),
            sheet_json=MemoryManager._compact_json(
                MemoryManager.build_character_sheet(
                    avatar,
                    status_catalog=status_catalog,
                    ability_detail=ability_detail,
                    entity_states=entity_states,
                    include_switch_states=(location_detail_level == "concise"),
                    include_item_resources=include_item_resources,
                    # Only the narration plays the hero; the mechanics pass has no use for it.
                    include_persona=(location_detail_level == "full"),
                )
            ),
        )
