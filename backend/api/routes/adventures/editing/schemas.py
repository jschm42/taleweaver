"""Request models for the adventure editor endpoints."""

import logging
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from backend.engine.rules.item_stacks import MAX_STACK_QUANTITY

logger = logging.getLogger(__name__)


# Attribute and armor class bonuses of a WEAPON / WEARABLE item, applied while it is equipped.
ITEM_STAT_MODIFIERS = (
    "stat_modifier_strength",
    "stat_modifier_dexterity",
    "stat_modifier_intelligence",
    "stat_modifier_wisdom",
    "stat_modifier_charisma",
    "stat_modifier_armor_class",
)


class HeldStack(BaseModel):
    """How much of one stack item lies at the edited scene, container or NPC."""

    item_id: str = Field(min_length=1, max_length=50)
    quantity: int = Field(ge=1, le=MAX_STACK_QUANTITY)
    hidden: bool = False


class EntityUpdateRequest(BaseModel):
    target_type: Literal["cover", "scene", "npc", "object", "protagonist", "exit"]
    target_id: str
    new_id: Optional[str] = None
    name: Optional[str] = None
    teaser: Optional[str] = None
    description: Optional[str] = None
    hp: Optional[int] = None
    mana: Optional[int] = None
    stamina: Optional[int] = None
    goal: Optional[str] = None
    character: Optional[str] = None
    # NPC TTS voice; an empty string clears it so the voice is cast automatically.
    voice: Optional[str] = None
    # Visual keywords for image prompts; maps to ``cover_appearance`` for the cover.
    appearance: Optional[str] = Field(default=None, max_length=300)
    npc_type: Optional[str] = None
    is_killable: Optional[bool] = None
    item_type: Optional[str] = None
    is_portable: Optional[bool] = None
    locked: Optional[bool] = None
    # Items: a quest item can never be given to NPCs or taken away by the Game Master.
    quest_item: Optional[bool] = None
    # Items: optional pre-action condition guards {action: {expression, fail_message}}.
    action_guards: Optional[dict[str, dict[str, Any]]] = None
    # Items: optional lower-case labels for scripts, editor filters, and shops.
    tags: Optional[list[str]] = None
    # Items: optional single resource {label, max, current, cost_per_use, empty_message}.
    resource: Optional[dict[str, Any]] = None
    # TIME_SKIP items: {options, free_choice, min_duration, max_duration, effects}.
    time_skip: Optional[dict[str, Any]] = None
    on_depleted_script: Optional[str] = None
    on_depleted_text: Optional[str] = None
    # Items: a quantity under one ID {quantity, max, places: [{at, quantity, hidden}]}. Without
    # "places" the stored ones stay; the editor sets them on the holder with ``held_stacks``.
    stack: Optional[dict[str, Any]] = None
    on_stack_added_script: Optional[str] = None
    on_stack_added_text: Optional[str] = None
    on_stack_removed_script: Optional[str] = None
    on_stack_removed_text: Optional[str] = None
    on_stack_empty_script: Optional[str] = None
    on_stack_empty_text: Optional[str] = None
    # Exits: the target scene is known from the start.
    revealed: Optional[bool] = None
    # Exits: False makes it a solo passage (the companion stays behind).
    companions_allowed: Optional[bool] = None
    # Exits: in-game minutes the way takes (0 = none) and the journey's description.
    travel_minutes: Optional[int] = Field(default=None, ge=0, le=525600)
    travel_label: Optional[str] = Field(default=None, max_length=100)
    # Exits: opening hours / NPC present (engine/rules/exit_access.py); {} = always open.
    access: Optional[dict[str, Any]] = None
    # Scenes: fast travel point and its unlock mode ("visit" or "script").
    is_fast_travel_point: Optional[bool] = None
    fast_travel_unlock: Optional[Literal["visit", "script"]] = None
    code_to_unlock: Optional[str] = None
    item_to_unlock: Optional[str] = None
    rule_to_unlock: Optional[str] = None
    inventory: Optional[list] = None
    is_in_inventory: Optional[bool] = None
    text_log_content: Optional[str] = None
    text_log_format: Optional[str] = None
    exit_type: Optional[str] = None
    wearable_slots: Optional[list[str]] = None
    combination_ingredients: Optional[list[str]] = None
    reveal_rule: Optional[str] = None
    is_hidden: Optional[bool] = None
    spatial_position: Optional[str] = None
    reveals_item_id: Optional[str] = None
    pickup_trigger_mode: Optional[str] = None
    pickup_trigger_cue: Optional[str] = None
    switch_states: Optional[list[str]] = None
    switch_state_labels: Optional[dict[str, str]] = None
    switch_initial_state: Optional[str] = None
    switch_disabled_states: Optional[list[str]] = None
    switch_status_text: Optional[str] = None
    switch_transitions: Optional[list[dict[str, Any]]] = None
    on_success_script: Optional[str] = None
    on_failure_script: Optional[str] = None
    effects: Optional[dict[str, Any]] = None
    stat_modifier_strength: Optional[int] = None
    stat_modifier_dexterity: Optional[int] = None
    stat_modifier_intelligence: Optional[int] = None
    stat_modifier_wisdom: Optional[int] = None
    stat_modifier_charisma: Optional[int] = None
    stat_modifier_armor_class: Optional[int] = None
    current_scene_id: Optional[str] = None
    strength: Optional[int] = None
    intelligence: Optional[int] = None
    wisdom: Optional[int] = None
    dexterity: Optional[int] = None
    charisma: Optional[int] = None
    armor_class: Optional[int] = None
    exp: Optional[int] = None
    equipment: Optional[dict[str, Any]] = None
    decorative_objects: Optional[list[str]] = None
    audio_track_id: Optional[str] = Field(default=None, max_length=50)
    is_respawn_point: Optional[bool] = None
    # World section (region) of a scene; every scene has one, so "" keeps the current one.
    section_id: Optional[str] = Field(default=None, max_length=50)
    on_pickup_script: Optional[str] = None
    on_pickup_text: Optional[str] = None
    on_drop_script: Optional[str] = None
    on_drop_text: Optional[str] = None
    on_equip_script: Optional[str] = None
    on_equip_text: Optional[str] = None
    on_unequip_script: Optional[str] = None
    on_unequip_text: Optional[str] = None
    on_interact_script: Optional[str] = None
    on_interact_text: Optional[str] = None
    on_defeat_script: Optional[str] = None
    on_defeat_text: Optional[str] = None
    on_protagonist_enters_scene_script: Optional[str] = None
    on_protagonist_enters_scene_text: Optional[str] = None
    on_receive_item_script: Optional[str] = None
    on_receive_item_text: Optional[str] = None
    on_recruit_success_script: Optional[str] = None
    on_recruit_success_text: Optional[str] = None
    on_recruit_failure_script: Optional[str] = None
    on_recruit_failure_text: Optional[str] = None
    reveal_guard_expression: Optional[str] = None
    memory_slots: Optional[int] = Field(default=None, ge=0, le=8)
    # Attitude towards the hero: -2..2 or its word; "" removes it (engine/attitudes/core.py)
    attitude: Optional[int | str] = None
    # Scenes, containers, NPCs: full list of the item stacks there (entity_update/held_stacks.py)
    held_stacks: Optional[list[HeldStack]] = None
    # Scene spawners, full list; [] removes them (engine/rules/spawners.py)
    spawners: Optional[list[dict[str, Any]]] = None
    # Dice checks of a scene, exit, NPC or object; [] removes them (engine/checks/authored.py)
    checks: Optional[list[dict[str, Any]]] = None
    red_lines: Optional[list[str]] = None
    # NPC conversations (engine/conversations/npc_fields.py)
    relations: Optional[list[dict[str, Any]]] = None
    chatty: Optional[bool] = None
    conversation_topics: Optional[list[dict[str, Any]]] = None
    # NPC daily routine (engine/rules/npc_routines.py)
    routine: Optional[list[dict[str, Any]]] = None
    stay_while_engaged: Optional[bool] = None
    # Pool NPC: only copies of it appear (engine/rules/pool_npc.py)
    is_template: Optional[bool] = None
    on_enter_scene_script: Optional[str] = None
    on_enter_scene_text: Optional[str] = None
    on_leave_scene_script: Optional[str] = None
    on_leave_scene_text: Optional[str] = None
    helpers_script: Optional[str] = None
    on_open_exit_script: Optional[str] = None
    on_open_exit_text: Optional[str] = None
    on_exit_used_script: Optional[str] = None
    on_exit_used_text: Optional[str] = None
    unlock_expression: Optional[str] = None
    on_unlock_success_script: Optional[str] = None
    on_unlock_success_text: Optional[str] = None
    on_unlock_failure_script: Optional[str] = None
    on_unlock_failure_text: Optional[str] = None
    on_items_added_script: Optional[str] = None
    on_items_added_text: Optional[str] = None
    on_items_removed_script: Optional[str] = None
    on_items_removed_text: Optional[str] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    on_read_script: Optional[str] = None
    on_read_text: Optional[str] = None
    result_item_ids: Optional[list[str]] = None
    kept_ingredients: Optional[list[str]] = None
    craft_guard_expression: Optional[str] = None
    on_craft_success_script: Optional[str] = None
    on_craft_success_text: Optional[str] = None
    on_craft_failure_script: Optional[str] = None
    on_craft_failure_text: Optional[str] = None
    # CONSUMABLE status triggers (format 1.7.0)
    apply_status_effects: Optional[list[dict[str, Any]]] = None
    cure_status_effects: Optional[list[str]] = None
    cure_categories: Optional[list[str]] = None
    cure_tags: Optional[list[str]] = None
    on_consume_script: Optional[str] = None
    on_consume_text: Optional[str] = None
    # WEAPON items (see backend/engine/combat/weapons.py)
    damage_dice: Optional[str] = None
    weapon_cost_type: Optional[str] = None
    weapon_cost_value: Optional[int] = None
    weapon_category: Optional[str] = None
    weapon_hit_stat: Optional[str] = None
    weapon_effects: Optional[list[dict[str, Any]]] = None
    on_hp_change_script: Optional[str] = None
    on_hp_change_text: Optional[str] = None
    on_status_change_script: Optional[str] = None
    on_status_change_text: Optional[str] = None
    is_hidden: Optional[bool] = None
    reveal_rule: Optional[str] = None
    moveable: Optional[bool] = None
    allowed_scenes: Optional[list[str]] = None
    notes: Optional[str] = None
    # CONSUMABLE fields (format 1.7.0)
    effects: Optional[dict[str, Any]] = None
    apply_status_effects: Optional[list[dict[str, Any]]] = None
    cure_status_effects: Optional[list[str]] = None
    cure_categories: Optional[list[str]] = None
    cure_tags: Optional[list[str]] = None
    on_consume_script: Optional[str] = None
    on_consume_text: Optional[str] = None
    dynamic_zone: Optional[dict[str, Any]] = None


class StartSceneUpdateRequest(BaseModel):
    scene_id: str


class SceneCreateRequest(BaseModel):
    scene_id: str
    label: str
    description: str = ""
    image_url: Optional[str] = None
    decorative_objects: Optional[list[str]] = None
    dynamic_zone: Optional[dict[str, Any]] = None
    # World section (region) the new scene belongs to (empty: the first built region).
    section_id: Optional[str] = Field(default=None, max_length=50)


class ExitCreateRequest(BaseModel):
    from_scene_id: str
    to_scene_id: str = ""
    # Required: names the passage itself ("an old rusty gate"), the same from both sides.
    label: str
    exit_type: Literal["one_way", "bidirectional"] = "one_way"
    is_locked: bool = False
    # The target scene is known from the start (shown on the exit tile and map).
    is_revealed: bool = False
    # False: a solo passage, the companion stays behind.
    companions_allowed: bool = True
    # In-game minutes the way takes and how the journey is described.
    travel_minutes: Optional[int] = Field(default=None, ge=0, le=525600)
    travel_label: Optional[str] = Field(default=None, max_length=100)
    # Exits: opening hours / NPC present (engine/rules/exit_access.py); {} = always open.
    access: Optional[dict[str, Any]] = None
    checks: Optional[list[dict[str, Any]]] = None
    lock_description: Optional[str] = None
    code_to_unlock: Optional[str] = None
    item_to_unlock: Optional[str] = None
    rule_to_unlock: Optional[str] = None
    unlock_expression: Optional[str] = None
    on_open_exit_script: Optional[str] = None
    on_open_exit_text: Optional[str] = None
    on_exit_used_script: Optional[str] = None
    on_exit_used_text: Optional[str] = None
    on_unlock_success_script: Optional[str] = None
    on_unlock_success_text: Optional[str] = None
    on_unlock_failure_script: Optional[str] = None
    on_unlock_failure_text: Optional[str] = None
    dynamic_zone: Optional[dict[str, Any]] = None


class EntityCreateRequest(BaseModel):
    entity_id: str
    entity_type: Literal["NPC", "OBJECT"]
    scene_id: str
    name: str
    description: str
    appearance: Optional[str] = Field(default=None, max_length=300)
    image_url: Optional[str] = None
    item_type: Optional[str] = None
    is_portable: Optional[bool] = None
    goal: Optional[str] = None
    character: Optional[str] = None
    npc_type: Optional[str] = None
    hp: Optional[int] = None
    stamina: Optional[int] = None
    mana: Optional[int] = None
    is_killable: Optional[bool] = None
    metadata_json: Optional[dict[str, Any]] = None
    wearable_slots: Optional[list[str]] = None
    combination_ingredients: Optional[list[str]] = None
    result_item_ids: Optional[list[str]] = None
    kept_ingredients: Optional[list[str]] = None
    stat_modifier_strength: Optional[int] = None
    stat_modifier_dexterity: Optional[int] = None
    stat_modifier_intelligence: Optional[int] = None
    stat_modifier_wisdom: Optional[int] = None
    stat_modifier_charisma: Optional[int] = None
    stat_modifier_armor_class: Optional[int] = None
    inventory: Optional[list] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    is_hidden: Optional[bool] = None
    reveal_rule: Optional[str] = None
    moveable: Optional[bool] = None
    allowed_scenes: Optional[list[str]] = None
    notes: Optional[str] = None
    # CONSUMABLE fields (format 1.7.0)
    effects: Optional[dict[str, Any]] = None
    apply_status_effects: Optional[list[dict[str, Any]]] = None
    cure_status_effects: Optional[list[str]] = None
    cure_categories: Optional[list[str]] = None
    cure_tags: Optional[list[str]] = None
    on_consume_script: Optional[str] = None
    on_consume_text: Optional[str] = None
    action_guards: Optional[dict[str, dict[str, Any]]] = None
    tags: Optional[list[str]] = None
    resource: Optional[dict[str, Any]] = None
    # TIME_SKIP items: {options, free_choice, min_duration, max_duration, effects}.
    time_skip: Optional[dict[str, Any]] = None
    on_depleted_script: Optional[str] = None
    on_depleted_text: Optional[str] = None
    # Items: a quantity under one ID {quantity, max, places: [{at, quantity, hidden}]}.
    stack: Optional[dict[str, Any]] = None
    on_stack_added_script: Optional[str] = None
    on_stack_added_text: Optional[str] = None
    on_stack_removed_script: Optional[str] = None
    on_stack_removed_text: Optional[str] = None
    on_stack_empty_script: Optional[str] = None
    on_stack_empty_text: Optional[str] = None


class QuestCreateRequest(BaseModel):
    id: str
    title: str
    description: str = ""
    goal: str = ""
    impact: str = ""
    exp_reward: int = 0
    is_main: bool = False
    # Hard rules, the chapter the quest belongs to and its region (all optional).
    required_item_id: Optional[str] = None
    required_scene_id: Optional[str] = None
    required_defeated_npc_id: Optional[str] = None
    guard_expression: Optional[str] = None
    sequence_id: Optional[str] = None
    section_id: Optional[str] = Field(default=None, max_length=50)


class AwardCreateRequest(BaseModel):
    key: str
    title: str
    description: str = ""
    tier: Literal["bronze", "silver", "gold", "negative"] = "bronze"
    requirement: str = ""
    is_earned: bool = False


class ScriptCreateRequest(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    trigger: str = "on_turn_start"
    target: Optional[str] = None
    code: str = ""
    priority: int = 100
    is_active: bool = True


class StatusEffectUpsertRequest(BaseModel):
    id: str
    name: str
    description: str = ""
    category: str = "debuff"
    icon: str = ""
    color: str = ""
    duration_ticks: Optional[int] = None
    tick_interval_ticks: Optional[int] = None
    max_ticks: Optional[int] = None
    tick_mode: Literal["time_ticks", "turns"] = "time_ticks"
    stacking: Literal["refresh", "stack", "ignore"] = "refresh"
    max_stacks: int = 1
    on_apply_effects: Optional[dict[str, int | str]] = None
    tick_effects: Optional[dict[str, int | str]] = None
    stat_modifiers: Optional[dict[str, int]] = None
    cure_tags: list[str] = Field(default_factory=list)
    gm_narration_hint: str = ""
    on_apply_script: str = ""
    on_tick_script: str = ""
    on_expire_script: str = ""
    on_cure_script: str = ""
