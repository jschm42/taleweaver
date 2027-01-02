"""World-generation schema for objects (items, containers, switches, recipes)."""

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.combat_profile_schemas import WeaponEffectSchema
from backend.engine.world.resting_schemas import TimeSkipSchema
from backend.engine.world.schema_base import WorldBaseSchema
from backend.engine.world.status_effect_schema import ConsumableApplyStatusSchema
from backend.engine.world.switch_schemas import (
    SwitchOutcomeSchema,
    SwitchStateLabelSchema,
    SwitchTransitionSchema,
)
from backend.engine.world.world_check_schema import AuthoredCheckSchema


class ItemResourceSchema(WorldBaseSchema):
    label: str = Field(
        default="Charges",
        description="Short player-facing label for the resource, e.g. 'Charges', 'Ammo', 'Fuel', 'Durability'.",
    )
    item_id: str = Field(
        default="",
        description="ID of a stack item (object with 'stack') that is used up instead of an own counter, e.g. the arrows of a bow or the oil of a lantern. Leave max and current out then.",
    )
    max: int | None = Field(
        default=None,
        ge=1,
        le=9999,
        description="Maximum resource value (>= 1). Required unless item_id is set.",
    )
    current: int | None = Field(
        default=None,
        ge=0,
        le=9999,
        description="Starting value (defaults to max when omitted).",
    )
    cost_per_use: int = Field(
        default=1,
        ge=0,
        le=9999,
        description="Units spent each time the item is used (consume, attack, or switching on).",
    )
    empty_message: str = Field(
        default="",
        description="Optional message shown when the item has too few units left to use.",
    )


class StackPlaceSchema(WorldBaseSchema):
    at: str = Field(..., description="ID of the scene, container or NPC that holds some of it.")
    quantity: int = Field(default=1, ge=1, le=999999, description="How many are there.")
    hidden: bool = Field(
        default=False, description="In a scene only: hidden until discovered or revealed."
    )


class ItemStackSchema(WorldBaseSchema):
    quantity: int = Field(
        default=1, ge=1, le=999999, description="How many lie where the object itself is."
    )
    max: int = Field(
        default=0, ge=0, le=999999, description="Most the protagonist can carry, 0 = no limit."
    )
    places: list[StackPlaceSchema] = Field(
        default_factory=list, description="Further places that hold some of the same item."
    )


class ActionGuardSchema(WorldBaseSchema):
    action: Literal["equip", "unequip", "use", "pickup", "drop", "transfer"] = Field(
        ...,
        description="Item action guarded by the expression.",
    )
    expression: str = Field(
        ...,
        description="Python boolean expression evaluated with tw before the action runs.",
    )
    fail_message: str = Field(
        default="",
        description="Optional message shown to the player when the guard blocks the action.",
    )

    model_config = {"extra": "forbid"}


class WorldObjectSchema(WorldBaseSchema):
    id: str = Field(..., description="Unique slug for the object, e.g., GOLDEN_KEY")
    name: str = Field(..., description="Human-readable name")
    description: str = Field(..., description="Physical characteristics and details.")
    appearance: str = Field(
        default="",
        description="Comma-separated English visual keywords for the image generator (material, shape, color, condition), max 300 characters.",
    )
    start_scene_id: str = Field(..., description="The ID of the scene where the object starts.")
    spatial_position: str = Field(
        ...,
        description="Precise micro-location in the scene, e.g., 'on the dusty shelf', 'under the rug'",
    )

    item_type: str = Field(
        ...,
        description="One of: CONSUMABLE, WEARABLE, STATIC, CONSTRUCTABLE, PICKABLE, WEAPON, TOOL, KEY, READABLE, CONTAINER, SWITCH, TIME_SKIP (a bed, campfire, or hourglass that moves the clock; needs `time_skip`), CONTAINER_SWITCH (one appliance that is both a container and a switch, e.g. a microwave, vending machine or fuse box)",
    )
    wearable_slots: list[str] = Field(
        default_factory=list,
        description=(
            "If WEARABLE or WEAPON, the slots it fits: Head, Neck, Chest, Back, Arms, Hands, "
            "Waist, Legs, Feet, Ring (either ring slot), MainHand, OffHand. Use [] if none."
        ),
    )
    is_hidden: bool = Field(
        ..., description="If True, the player must SEARCH or trigger an event to see this."
    )
    reveal_rule: Optional[str] = Field(
        default="",
        description=(
            "If is_hidden=True: the condition that reveals this object. "
            "E.g. 'If the prot searches the desk', 'If the prot picks up IRON_KEY'. "
            "Use 'script' if only a script, crafting or reveals_item_id may reveal it. "
            "Use empty string if not hidden."
        ),
    )
    is_portable: bool = Field(
        ..., description="Whether the item can be picked up. False for STATIC objects."
    )
    code_to_unlock: Optional[str] = Field(
        default="",
        description="Deterministic access code for locked containers, e.g. ALPHA or 4711. May be empty for open containers.",
    )
    item_to_unlock: Optional[str] = Field(
        default="",
        description="Deterministic item ID required to unlock this container. May be empty for open containers.",
    )
    rule_to_unlock: Optional[str] = Field(
        default="",
        description="Avoid: a narrative rule the GM judges. Prefer code_to_unlock, item_to_unlock or unlock_expression. Usually empty.",
    )
    locked: Optional[bool] = Field(
        default=None,
        description=(
            "Optional explicit lock flag. CONTAINER/CONTAINER_SWITCH: true = must be unlocked before it "
            "opens (normally derived from the unlock fields, so leave null). Any other item type: "
            "true = TAKE-LOCKED, visible and inspectable but cannot be picked up until a script "
            "(tw.objects.unlock) or a switch outcome (unlock_item) releases it. Use null if not needed."
        ),
    )
    quest_item: Optional[bool] = Field(
        default=None,
        description=(
            "true = QUEST ITEM: the story depends on it, so the player can never give it to an "
            "NPC or companion and the Game Master cannot take it away (scripts still can, e.g. "
            "tw.player.transfer_item for a hand-in). Use for MacGuffins and plot keys. Use null "
            "otherwise."
        ),
    )
    checks: Optional[list[AuthoredCheckSchema]] = Field(
        default=None,
        description=(
            "Dice checks on this object (rule mode rpg), e.g. deciphering an inscription. "
            "Null for most objects."
        ),
    )
    min_items: Optional[int] = Field(
        default=None,
        description="Only for CONTAINER/CONTAINER_SWITCH: minimum number of stored items the puzzle expects (e.g. 3 fuses in a fuse box); scripts read it via .has_min_items. Use null if none.",
    )
    max_items: Optional[int] = Field(
        default=None,
        description="Only for CONTAINER/CONTAINER_SWITCH: maximum number of items the container accepts (e.g. 1 for a microwave). Use null for unlimited.",
    )
    combination_ingredients: list[str] = Field(
        default_factory=list,
        description="Item IDs required to trigger a combination. For a CONSTRUCTABLE recipe, list ALL ingredient ids (minimum 2) that must be combined. Use [] if none.",
    )
    result_item_ids: list[str] = Field(
        default_factory=list,
        description="Only for CONSTRUCTABLE recipes: ids of the separate, regular items (any item type, is_hidden=True) that crafting reveals. Minimum 1 for a recipe; never a CONSTRUCTABLE or one of the recipe's ingredients. Use [] otherwise.",
    )
    kept_ingredients: list[str] = Field(
        default_factory=list,
        description="Only for CONSTRUCTABLE recipes: ingredient ids that are NOT consumed by crafting (e.g. a tool). Must be a subset of combination_ingredients. Use [] if all ingredients are consumed.",
    )
    reveals_item_id: Optional[str] = Field(
        default="",
        description="Item slug revealed when combination occurs. Not used by CONSTRUCTABLE recipes (use result_item_ids). Use empty string if none.",
    )

    # Stat Modifiers
    stat_modifier_strength: int = Field(0, description="Strength bonus. Use 0 if none.")
    stat_modifier_dexterity: int = Field(0, description="Dexterity bonus. Use 0 if none.")
    stat_modifier_intelligence: int = Field(0, description="Intelligence bonus. Use 0 if none.")
    stat_modifier_wisdom: int = Field(0, description="Wisdom bonus. Use 0 if none.")
    stat_modifier_charisma: int = Field(0, description="Charisma bonus. Use 0 if none.")
    stat_modifier_armor_class: int = Field(0, description="Armor class bonus. Use 0 if none.")
    hp_change: int = Field(0, description="HP restoration or damage when consumed. Use 0 if none.")
    stamina_change: int = Field(0, description="Stamina restoration when consumed. Use 0 if none.")
    mana_change: int = Field(0, description="Mana restoration when consumed. Use 0 if none.")
    apply_status_effects: list[ConsumableApplyStatusSchema] = Field(
        default_factory=list,
        description="Only for CONSUMABLE items: declarative status effects applied when consumed.",
    )
    cure_status_effects: list[str] = Field(
        default_factory=list,
        description="Only for CONSUMABLE items: exact status effect IDs cured when consumed.",
    )
    cure_categories: list[str] = Field(
        default_factory=list,
        description="Only for CONSUMABLE items: status categories cured when consumed (e.g. ['poison'], ['all']).",
    )
    cure_tags: list[str] = Field(
        default_factory=list,
        description="Only for CONSUMABLE items: cure tags matched against status effect cure_tags (e.g. ['antidote']).",
    )
    on_consume_script: Optional[str] = Field(
        default="",
        description="Only for CONSUMABLE items: optional script executed when consumed. Use empty string for none.",
    )
    on_consume_text: Optional[str] = Field(
        default="",
        description="Only for CONSUMABLE items: optional text output when consumed. Use empty string for none.",
    )

    inventory: list[str] = Field(
        default_factory=list,
        description="List of object IDs inside this container object. Use [] if empty.",
    )
    text_log_content: Optional[str] = Field(
        default="",
        description="Only for READABLE objects: visible text content, max 500 characters. Must be non-empty for READABLE objects. Paragraphs are allowed (use blank lines). Use empty string for non-readable items.",
    )
    text_log_format: Optional[str] = Field(
        default="",
        description="Only for READABLE objects: one of DOCUMENT, SCROLL, BOOK, SIGN. Use empty string for non-readable items.",
    )
    switch_states: list[str] = Field(
        default_factory=list,
        description="For SWITCH, CONTAINER_SWITCH, and optionally any other non-CONSTRUCTABLE object with toggleable states (e.g. a lantern, phone, or handcuffs): ordered state IDs used by scripts and transitions, e.g. ['OFF','ON']. Each ID: 1-15 characters, upper-case letters, digits, '_' or '-'.",
    )
    switch_state_labels: list[SwitchStateLabelSchema] = Field(
        default_factory=list,
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: optional in-game text per state ID (max 20 characters each). States without a label show their ID. Use [] if the IDs read well.",
    )
    switch_initial_state: Optional[str] = Field(
        default="",
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: initial state value.",
    )
    switch_disabled_states: list[str] = Field(
        default_factory=list,
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: state IDs that start disabled (shown locked, not clickable) until a script calls tw.switches.enable_state(id, state). Use [] if all states are available.",
    )
    switch_status_text: Optional[str] = Field(
        default="",
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: optional hint shown inside the switch panel, e.g. 'No power. Insert a fuse first.' Scripts update it via set_status_text/clear_status_text. Use empty string for none.",
    )
    switch_transitions: list[SwitchTransitionSchema] = Field(
        default_factory=list,
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: deterministic transitions with optional gates and fail_message.",
    )
    switch_outcomes: list[SwitchOutcomeSchema] = Field(
        default_factory=list,
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: state-based effects (unlock_exit, unlock_container, unlock_item, lock_item, story_flag).",
    )
    on_success_script: Optional[str] = Field(
        default="",
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: optional script executed when a transition succeeds. Use empty string for none.",
    )
    on_failure_script: Optional[str] = Field(
        default="",
        description="For SWITCH, CONTAINER_SWITCH, or any non-CONSTRUCTABLE object with switch_states: optional script executed when a transition fails. Use empty string for none.",
    )
    source_asset_id: Optional[str] = Field(
        None, description="Optional source object ID to reuse an old item image."
    )
    damage_dice: Optional[str] = Field(
        "1d8", description="Only for WEAPON items: damage formula (e.g. 1d8, 2d6, 1d10+1)."
    )
    weapon_cost_type: Optional[Literal["stamina", "mana"]] = Field(
        "stamina", description="Only for WEAPON items: resource type consumed on attack."
    )
    weapon_cost_value: Optional[int] = Field(
        20, description="Only for WEAPON items: amount of resource consumed on attack."
    )
    weapon_category: Optional[Literal["MELEE", "RANGED", "MAGIC"]] = Field(
        None, description="Only for WEAPON items: MELEE (default), RANGED or MAGIC."
    )
    weapon_hit_stat: Optional[
        Literal["strength", "dexterity", "intelligence", "wisdom", "charisma"]
    ] = Field(
        None,
        description="Only for WEAPON items: stat added to the d20 attack roll (default dexterity).",
    )
    weapon_effects: list[WeaponEffectSchema] = Field(
        default=[],
        description=(
            "Only for WEAPON items: up to 4 extra effects applied on a hit, e.g. "
            "[{target:'target', stat:'stamina', amount:'-1d4'}] (poison) or "
            "[{target:'self', stat:'hp', amount:'+2'}] (life drain)."
        ),
    )
    on_pickup_script: Optional[str] = Field(
        default="",
        description="Optional script executed when the item is picked up. Use empty string for none.",
    )
    on_pickup_text: Optional[str] = Field(
        default="",
        description="Optional text output when the item is picked up. Use empty string for none.",
    )
    on_drop_script: Optional[str] = Field(
        default="",
        description="Optional script executed when the item is dropped. Use empty string for none.",
    )
    on_drop_text: Optional[str] = Field(
        default="",
        description="Optional text output when the item is dropped. Use empty string for none.",
    )
    on_equip_script: Optional[str] = Field(
        default="",
        description="Optional script executed when the item is equipped (only for equippables). Use empty string for none.",
    )
    on_equip_text: Optional[str] = Field(
        default="",
        description="Optional text output when the item is equipped. Use empty string for none.",
    )
    on_unequip_script: Optional[str] = Field(
        default="",
        description="Optional script executed when the item is unequipped. Use empty string for none.",
    )
    on_unequip_text: Optional[str] = Field(
        default="",
        description="Optional text output when the item is unequipped. Use empty string for none.",
    )
    on_interact_script: Optional[str] = Field(
        default="",
        description="Optional script executed whenever the protagonist interacts with this object (inspects, uses, pushes, tampers with it), also for objects that cannot be picked up. Use empty string for none.",
    )
    on_interact_text: Optional[str] = Field(
        default="",
        description="Optional text output whenever the protagonist interacts with this object. Use empty string for none.",
    )
    unlock_expression: Optional[str] = Field(
        default="",
        description="Deterministic script guard expression evaluated when unlocking this container. Keep empty if none.",
    )
    on_unlock_success_script: Optional[str] = Field(
        default="",
        description="Optional script executed when container (or container-switch) unlocking succeeds. Use empty string for none.",
    )
    on_unlock_success_text: Optional[str] = Field(
        default="",
        description="Optional text output when container (or container-switch) unlocking succeeds. Use empty string for none.",
    )
    on_unlock_failure_script: Optional[str] = Field(
        default="",
        description="Optional script executed when container (or container-switch) unlocking fails. Use empty string for none.",
    )
    on_unlock_failure_text: Optional[str] = Field(
        default="",
        description="Optional text output when container (or container-switch) unlocking fails. Use empty string for none.",
    )
    on_items_added_script: Optional[str] = Field(
        default="",
        description="Optional script executed after the player put items into this container (added_items, added_item_ids in scope). Use empty string for none.",
    )
    on_items_added_text: Optional[str] = Field(
        default="",
        description="Optional text output after the player put items into this container. Use empty string for none.",
    )
    on_items_removed_script: Optional[str] = Field(
        default="",
        description="Optional script executed after the player took or dropped items out of this container (removed_items, removed_item_ids in scope). Use empty string for none.",
    )
    on_items_removed_text: Optional[str] = Field(
        default="",
        description="Optional text output after the player took items out of this container. Use empty string for none.",
    )
    on_read_script: Optional[str] = Field(
        default="",
        description="Only for READABLE objects: optional script executed when read. Use empty string for none.",
    )
    on_read_text: Optional[str] = Field(
        default="",
        description="Only for READABLE objects: optional text output when read. Use empty string for none.",
    )
    craft_guard_expression: Optional[str] = Field(
        default="",
        description="Only for CONSTRUCTABLE recipes: optional script guard expression evaluated during crafting. Keep empty if none.",
    )
    on_craft_success_script: Optional[str] = Field(
        default="",
        description="Only for CONSTRUCTABLE recipes: optional script executed when crafting succeeds. Use empty string for none.",
    )
    on_craft_success_text: Optional[str] = Field(
        default="",
        description="Only for CONSTRUCTABLE recipes: optional text shown instead of the default message when crafting succeeds. Use empty string for none.",
    )
    on_craft_failure_script: Optional[str] = Field(
        default="",
        description="Only for CONSTRUCTABLE recipes: optional script executed when crafting fails. Use empty string for none.",
    )
    on_craft_failure_text: Optional[str] = Field(
        default="",
        description="Only for CONSTRUCTABLE recipes: optional text shown instead of the default message when the craft guard blocks. Use empty string for none.",
    )
    action_guards: list[ActionGuardSchema] = Field(
        default_factory=list,
        description="Optional pre-action guards (for any non-CONSTRUCTABLE item) that allow or block equip, unequip, use, pickup, drop or transfer.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Optional lower-case item tags for scripts, editor filters, and shops (e.g. ['food', 'stolen']). Up to 12 tags, 1-32 chars each.",
    )
    resource: ItemResourceSchema | None = Field(
        default=None,
        description="Optional single resource (charges, ammo, fuel, durability) for any non-CONSTRUCTABLE item.",
    )
    time_skip: TimeSkipSchema | None = Field(
        default=None,
        description="Only for TIME_SKIP items (required there): the times the player can choose.",
    )
    on_depleted_script: str = Field(
        default="",
        description="Optional script executed once when this item's resource drops from > 0 to 0.",
    )
    on_depleted_text: str = Field(
        default="",
        description="Optional system message shown when this item's resource reaches 0.",
    )
    stack: ItemStackSchema | None = Field(
        default=None,
        description="Optional quantity for things that come in numbers (coins, arrows, potions): one object, many pieces. Null for single things, never for WEAPON, WEARABLE, container, switch or CONSTRUCTABLE.",
    )
    on_stack_added_script: str = Field(
        default="",
        description="Optional script run when the protagonist got more of this stack item (item_id, quantity, old_quantity, change, amount in scope).",
    )
    on_stack_added_text: str = Field(
        default="",
        description="Optional system message shown when the protagonist got more of this stack item.",
    )
    on_stack_removed_script: str = Field(
        default="",
        description="Optional script run when some of the carried stack was used, given away or dropped (item_id, quantity, old_quantity, change, amount in scope).",
    )
    on_stack_removed_text: str = Field(
        default="",
        description="Optional system message shown when some of the carried stack was used, given away or dropped.",
    )
    on_stack_empty_script: str = Field(
        default="",
        description="Optional script run when the last one of the carried stack is gone (item_id, quantity, old_quantity, change, amount in scope).",
    )
    on_stack_empty_text: str = Field(
        default="",
        description="Optional system message shown when the last one of the carried stack is gone.",
    )

    model_config = {"extra": "forbid"}
