from typing import Annotated, Any, Literal, Optional

from pydantic import AliasChoices, BaseModel, BeforeValidator, ConfigDict, Field, PrivateAttr

from backend.engine.checks.core import normalize_level, normalize_stat
from backend.engine.rules.status_effect_runtime import apply_status_effect
from backend.engine.rules.status_effect_stepper import (
    LEGACY_STATUS_TICKS,
    step_turn_status_effects,
)
from backend.models.avatar import Avatar


class GameOverError(Exception):
    """Thrown when the Avatar's HP falls to 0 or below during a rule evaluation."""

    pass


class ProtagonistDownError(GameOverError):
    """The protagonist fell to 0 HP. Adventures with respawn mode revive them instead."""

    pass


# Backward-compatible alias for modules not yet migrated to GameOverError
GameOverException = GameOverError


_NOTE_TEXT_KEYS = ("content", "text", "note", "value")


def _note_text(entry: Any) -> str:
    if not isinstance(entry, dict):
        return str(entry)
    for key in _NOTE_TEXT_KEYS:
        value = entry.get(key)
        if isinstance(value, str):
            return value
    return str(entry)


def _coerce_note_texts(value: Any) -> Any:
    """Some models wrap notes as objects (``{"type": "note", "content": ...}``); keep the text."""
    if not isinstance(value, list):
        return value
    return [_note_text(entry) for entry in value]


NoteTexts = Annotated[list[str], BeforeValidator(_coerce_note_texts)]

# A model's near miss ("Very Hard", "DEX") must not cost the player the whole turn.
CheckStat = Annotated[
    Literal["strength", "dexterity", "intelligence", "wisdom", "charisma"],
    BeforeValidator(normalize_stat),
]
CheckLevel = Annotated[
    Literal["easy", "medium", "hard", "very_hard"], BeforeValidator(normalize_level)
]


class InventoryItem(BaseModel):
    """
    A typed item acquired during gameplay.
    """

    id: Optional[str] = Field(
        None, validation_alias=AliasChoices("id", "item_id", "entity_id")
    )  # WorldEntity ID (if linked)
    name: str
    description: Optional[str] = None
    item_type: Optional[str] = None
    wearable_slots: Optional[list[str]] = None
    image_url: Optional[str] = None
    stat_modifier_strength: Optional[int] = None
    stat_modifier_dexterity: Optional[int] = None
    stat_modifier_intelligence: Optional[int] = None
    stat_modifier_wisdom: Optional[int] = None
    stat_modifier_charisma: Optional[int] = None
    stat_modifier_armor_class: Optional[int] = None

    # Consumable Effects (on-the-fly definition)
    hp_change: Optional[int] = None
    mana_change: Optional[int] = None
    stamina_change: Optional[int] = None

    # For spawned items
    spatial_position: Optional[str] = None

    # The full entry of the existing item, set by the backend; never part of the LLM schema.
    _known_entry: Optional[dict[str, Any]] = PrivateAttr(default=None)

    def bind_known_entry(self, entry: dict[str, Any]) -> None:
        """Remembers the item's full data (readable text, scripts, effects) for the inventory."""
        self._known_entry = {k: v for k, v in entry.items() if v is not None}

    def to_inventory_entry(self) -> dict[str, Any]:
        """The entry to store: the known item's data, with this item's own fields on top."""
        return {**(self._known_entry or {}), **self.model_dump(exclude_none=True)}


class EntityMovement(BaseModel):
    entity_id: str = Field(..., validation_alias=AliasChoices("entity_id", "id"))
    to_scene_id: Optional[str] = None
    to_spatial_position: Optional[str] = None


class ItemHandover(BaseModel):
    """A carried item the player hands to a character in the scene (see ``given_items``)."""

    item_id: str = Field(..., validation_alias=AliasChoices("item_id", "id", "item"))
    npc_id: str = Field(..., validation_alias=AliasChoices("npc_id", "npc", "to", "recipient"))


class StackAmount(BaseModel):
    """How many of a stack item (an item with a ``quantity``) this message is about."""

    item_id: str = Field(..., validation_alias=AliasChoices("item_id", "id", "item"))
    amount: int = Field(1, validation_alias=AliasChoices("amount", "quantity", "count"))


_STACK_AMOUNTS_DESCRIPTION = (
    "For items with a `quantity` only: how many of them the player uses up, pays, drops, hands "
    "over or takes this message. Null for everything else."
)


class ExitUpdate(BaseModel):
    from_scene_id: str
    to_scene_id: str
    is_locked: bool


class WorldEntityUpdate(BaseModel):
    """Used for changing an entity's name, description or visibility at runtime."""

    entity_id: str = Field(..., validation_alias=AliasChoices("entity_id", "id"))
    name: Optional[str] = None
    description: Optional[str] = None
    spatial_position: Optional[str] = None
    is_hidden: Optional[bool] = None
    is_defeated: Optional[bool] = None  # Marks NPC as permanently inert after defeat
    hp: Optional[int] = None
    max_hp: Optional[int] = None
    mana: Optional[int] = None
    stamina: Optional[int] = None
    stat_modifier_armor_class: Optional[int] = None
    is_attackable: Optional[bool] = None
    is_killable: Optional[bool] = None
    locked: Optional[bool] = None
    inventory: Optional[list[InventoryItem]] = None
    switch_state: Optional[str] = None
    notes: Optional[str] = None
    moveable: Optional[bool] = None
    allowed_scenes: Optional[list[str]] = None


class AttackRequest(BaseModel):
    """Requested by the GM to perform a combat action."""

    attacker_id: str  # Usually "PLAYER" or NPC ID
    target_id: str  # NPC ID or "PLAYER"
    hit_stat: str = "dexterity"  # The stat used for the hit roll
    damage_dice: str = "1d6"  # e.g. "1d8+2"
    reason: str


class AttackResult(BaseModel):
    """Detailed result of an attack."""

    attacker_id: str
    target_id: str
    hit_roll: int
    hit_modifier: int
    hit_total: int
    target_ac: int
    is_hit: bool
    damage_dice_str: str = "1d6"
    damage_rolls: list[int] = []
    damage_dice_total: int = 0
    damage_bonus: int = 0
    damage_total: int
    reason: str


class SkillCheckRequest(BaseModel):
    """Requested by the GM during the mechanics pass."""

    stat: CheckStat
    difficulty: CheckLevel = "medium"
    reason: str = Field("", description="What is attempted, in a few words.")
    affects: Optional[list[str]] = Field(
        None,
        description=(
            "IDs (exit target scenes, items, scenes, entities, soft rules) whose change in this "
            "answer only happens on a success. Null: everything the player gains."
        ),
    )
    help_id: Optional[str] = Field(
        None, description="ID of one carried item or known talent that clearly helps, else null."
    )
    npc_id: Optional[str] = Field(
        None, description="ID of the character the attempt is aimed at, else null."
    )
    check_id: Optional[str] = Field(
        None, description="ID from AUTHORED CHECKS when the attempt is one of them, else null."
    )


class SkillCheckResult(BaseModel):
    """Filled by the backend after performing the roll."""

    stat: str
    dc: int
    roll: int
    modifier: int
    total: int
    success: bool
    reason: str
    difficulty: str = "medium"
    bonus: int = 0
    grade: str = "success"
    # Nothing changed since the same attempt failed: the old result stands.
    repeated: bool = False
    # What depended on this check was taken out of the event.
    blocked: bool = False


class AdventureGenerationRequest(BaseModel):
    """
    Requested by the GM (NPC) to create a brand new adventure.
    """

    title: str
    prompt: str
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    generate_scene_images: bool = False
    selected_image_styles: Optional[list[str]] = None
    selected_tone: Optional[str] = None
    min_awards: Optional[int] = None
    max_awards: Optional[int] = None
    award_generation_enabled: bool = False
    quest_generation_enabled: bool = True
    min_quests: Optional[int] = None
    max_quests: Optional[int] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    container_generation_enabled: bool = True
    scripts_generation_enabled: bool = True
    min_containers: Optional[int] = None
    max_containers: Optional[int] = None
    text_log_generation_enabled: bool = True
    min_text_logs: Optional[int] = None
    max_text_logs: Optional[int] = None
    min_sequences: Optional[int] = None
    max_sequences: Optional[int] = None
    sequences: Optional[list[dict[str, Any]]] = None
    generation_strictness: Literal["strict", "creative"] = "creative"


class ToolResults(BaseModel):
    """Structured backend-filled tool outputs for adventure-generator interactions."""

    model_config = ConfigDict(extra="forbid")

    available_image_styles: Optional[list[str]] = None
    available_tones: Optional[list[str]] = None
    generation_success: Optional[bool] = None
    new_adventure_id: Optional[str] = None
    generation_error: Optional[str] = None


class WorldMemoryUpdate(BaseModel):
    description: str
    npc_id: Optional[str] = None
    emotion: Literal["positive", "negative", "neutral"] = "neutral"
    scope: Literal["local", "global"] = "global"
    scene_id: Optional[str] = None


class NpcMemoryUpdate(BaseModel):
    """One lasting fact a character with NPC MEMORY keeps about the protagonist."""

    npc_id: str
    key: str = Field(
        "", description="Short topic slug, e.g. player_name, deal, treatment; reuse to update."
    )
    text: str = Field("", description="One short English sentence; empty forgets the key.")


class NpcReactionReport(BaseModel):
    """What the protagonist did to a character listed under NPC ATTITUDE."""

    npc_id: str
    kind: Literal["provocation", "favour"]
    reason: str = Field("", description="What happened, in a few words.")


class AdventureGeneratorToolIntent(BaseModel):
    """Lightweight intent payload for adventure-generator tools in chat mode."""

    model_config = ConfigDict(extra="forbid")

    request_available_image_styles: bool = False
    request_available_tones: bool = False
    requested_adventure_generation: Optional[AdventureGenerationRequest] = None

    # Chat-mode progression intent (lightweight technical signals)
    hp_change: int = 0
    stamina_change: int = 0
    mana_change: int = 0
    new_inventory_items: Optional[list[InventoryItem]] = None
    removed_inventory_item_ids: Optional[list[str]] = None
    updated_inventory_items: Optional[list[InventoryItem]] = None
    spawned_items: Optional[list[InventoryItem]] = None
    given_items: Optional[list[ItemHandover]] = Field(
        None,
        description=(
            "Carried items the player hands to a character present in the scene this turn, "
            "in any wording or language (gives, hands over, offers and the character takes "
            "it). The engine moves each item into that character's inventory and runs its "
            "receive trigger; do not also list it in removed_inventory_item_ids or move it."
        ),
    )
    stack_amounts: Optional[list[StackAmount]] = Field(None, description=_STACK_AMOUNTS_DESCRIPTION)
    completed_quest_ids: Optional[list[str]] = None
    sequence_completed: bool = False
    earned_award_keys: Optional[list[str]] = None
    remember_notes: Optional[NoteTexts] = None
    forget_notes: Optional[NoteTexts] = None
    clear_notes: bool = False
    new_world_memories: Optional[list[WorldMemoryUpdate]] = None
    new_status_effects: Optional[list[str]] = None
    game_over: bool = False
    game_completed: bool = False
    status_note: Optional[str] = None

    # Discovery
    discovered_entity_ids: Optional[list[str]] = Field(
        None,
        description="List the IDs of any hidden items or NPCs the player has just discovered, uncovered, or found during this turn.",
    )

    # World State Updates
    new_scene_id: Optional[str] = None
    exit_label: Optional[str] = None
    moved_entities: Optional[list[EntityMovement]] = None
    updated_entities: Optional[list[WorldEntityUpdate]] = None
    deleted_entities: Optional[list[str]] = None

    extra_time_minutes: int = 0
    extra_time_units: Optional[float] = None
    companion_order: Optional[Literal["wait", "follow"]] = Field(
        None,
        description=(
            "Only when the player tells the COMPANION (see CURRENT STATE) to stay behind here "
            "('wait') or to come along again ('follow'), in any words or language. Else null."
        ),
    )

    tool_results: Optional[ToolResults] = None
    narrative_description: str = ""


class GameEvent(BaseModel):
    """
    Structured Output Schema for the LLM when in `strict_rules` mode.
    The LLM responds utilizing this strict schema.
    """

    narrative_description: str = ""
    hp_change: int = 0
    stamina_change: int = 0
    mana_change: int = 0
    new_status_effects: Optional[list[str]] = None
    new_inventory_items: Optional[list[InventoryItem]] = None
    removed_inventory_item_ids: Optional[list[str]] = Field(
        None,
        validation_alias=AliasChoices(
            "removed_inventory_item_ids", "removed_item_ids", "removed_items"
        ),
    )
    updated_inventory_items: Optional[list[InventoryItem]] = None
    spawned_items: Optional[list[InventoryItem]] = None
    given_items: Optional[list[ItemHandover]] = Field(
        None,
        description=(
            "Carried items the player hands to a character present in the scene this turn, "
            "in any wording or language (gives, hands over, offers and the character takes "
            "it). The engine moves each item into that character's inventory and runs its "
            "receive trigger; do not also list it in removed_inventory_item_ids or move it."
        ),
    )
    stack_amounts: Optional[list[StackAmount]] = Field(None, description=_STACK_AMOUNTS_DESCRIPTION)
    # Filled by the backend: part of a carried stack that is used up ({item ID: amount}).
    used_stacks: Optional[dict[str, int]] = None

    # Mapping & Navigation
    new_scene_id: Optional[str] = Field(
        None, validation_alias=AliasChoices("new_scene_id", "scene_id")
    )  # Unique ID for the new location (e.g. "FOREST_CLIFF")
    scene_label: Optional[str] = None  # Human readable name (e.g. "The Whispering Woods")
    exit_label: Optional[str] = None  # How the player got here (e.g. "ventured north")

    # Media
    image_prompt: Optional[str] = None  # Short prompt for AI image generation of this scene

    # World State Updates
    moved_entities: Optional[list[EntityMovement]] = None
    updated_exits: Optional[list[ExitUpdate]] = None
    updated_entities: Optional[list[WorldEntityUpdate]] = None
    deleted_entities: Optional[list[str]] = None  # List of IDs to remove
    discovered_entity_ids: Optional[list[str]] = Field(
        None,
        description="List the IDs of any hidden items or NPCs the player has just discovered, uncovered, or found during this turn.",
    )

    # Skill Checks & Combat
    requested_skill_checks: Optional[list[SkillCheckRequest]] = None
    skill_check_results: Optional[list[SkillCheckResult]] = None

    requested_attacks: Optional[list[AttackRequest]] = None
    attack_results: Optional[list[AttackResult]] = None

    # Time Management
    extra_time_minutes: int = Field(
        0,
        validation_alias=AliasChoices("extra_time_minutes", "extra_time", "time_passed"),
    )  # Extra minutes this action takes (added to turn base)
    extra_time_units: Optional[float] = Field(
        None,
        description=(
            "Extra time in the adventure's custom units (e.g. 0.5 or 2) when TIME SCALE "
            "specifies custom units; leave null for standard calendar minutes."
        ),
    )
    time_override_minutes: Optional[int] = Field(
        None,
        validation_alias=AliasChoices("time_override_minutes", "time_override"),
    )  # Absolute override for in_game_time (minutes)
    time_override_units: Optional[float] = Field(
        None,
        description=(
            "Absolute time override in the adventure's custom units; leave null unless "
            "jumping time in a custom-unit adventure."
        ),
    )
    start_datetime_override: Optional[str] = (
        None  # ISO string for start_datetime (shifts the entire calendar)
    )

    # Quest System
    completed_quest_ids: Optional[list[str]] = None

    # Award System
    earned_award_keys: Optional[list[str]] = None

    # Sequence System
    sequence_completed: bool = Field(
        False,
        description="Set to true if the protagonist has met the end condition for the current sequence.",
    )
    triggered_soft_rule_ids: Optional[list[str]] = Field(
        None,
        description="IDs from ACTIVE SOFT RULES whose condition the player's action fulfilled this message.",
    )

    companion_order: Optional[Literal["wait", "follow"]] = Field(
        None,
        description=(
            "Only when the player tells the COMPANION (see CURRENT STATE) to stay behind here "
            "('wait') or to come along again ('follow'), in any words or language. Else null."
        ),
    )

    combination_intent: bool = Field(
        False,
        description="Set to true if the player's message indicates they are attempting to combine, craft, mix, assemble, or use multiple items together (in any language).",
    )

    # Notes Tool
    remember_notes: Optional[NoteTexts] = None
    forget_notes: Optional[NoteTexts] = None
    clear_notes: bool = False
    new_world_memories: Optional[list[WorldMemoryUpdate]] = None
    npc_memories: Optional[list[NpcMemoryUpdate]] = Field(
        None,
        description=(
            "Lasting facts a character listed under NPC MEMORY (CURRENT STATE) will remember "
            "about the protagonist. Usually null."
        ),
    )

    npc_reactions: Optional[list[NpcReactionReport]] = Field(
        None,
        description=(
            "A clear provocation or real favour towards a character listed under NPC ATTITUDE "
            "(CURRENT STATE). Usually null."
        ),
    )

    # Status Updates
    game_over: bool = False
    game_completed: bool = False
    status_note: Optional[str] = None
    # Adventure Generator Tools
    request_available_image_styles: bool = False
    request_available_tones: bool = False
    requested_adventure_generation: Optional[AdventureGenerationRequest] = None
    tool_results: Optional[ToolResults] = None


# Maximum resource cap
RESOURCE_CAP = 200

# Maps legacy bare-string status-effect names to per-turn resource deltas.
STATUS_EFFECT_TICKS: dict = LEGACY_STATUS_TICKS


class RuleEngine:
    @staticmethod
    def apply_ticks(
        avatar: Avatar,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
        *,
        is_paused: bool = False,
        elapsed_ticks: int = 0,
    ) -> list[str]:
        """
        Applies per-turn resource changes for active turn-mode or legacy status effects.
        Returns a list of messages describing what happened.
        """
        result = step_turn_status_effects(
            avatar,
            status_catalog,
            is_paused=is_paused,
            elapsed_ticks=elapsed_ticks,
        )
        return list(result["messages"])

    @staticmethod
    def _find_item_index(inventory: list[dict], item_id: str | None) -> int | None:
        if not item_id:
            return None
        return next((i for i, item in enumerate(inventory) if item.get("id") == item_id), None)

    @staticmethod
    def _apply_inventory_updates(avatar: Avatar, updates: list) -> None:
        new_inv = list(avatar.inventory)
        modified = False
        for update in updates:
            idx = RuleEngine._find_item_index(new_inv, update.id)
            if idx is None:
                continue
            new_inv[idx] = {**new_inv[idx], **update.model_dump(exclude_none=True)}
            modified = True
        if modified:
            avatar.inventory = new_inv

    @staticmethod
    def _apply_inventory_additions(avatar: Avatar, items: list) -> None:
        # Reassign for SQLAlchemy state tracking; serialize Pydantic models to dicts
        new_inv = list(avatar.inventory)
        for item in items:
            item_dict = item.to_inventory_entry()
            # Replace an existing entry with the same ID, otherwise append
            idx = RuleEngine._find_item_index(new_inv, item.id)
            if idx is None:
                new_inv.append(item_dict)
            else:
                new_inv[idx] = item_dict
        avatar.inventory = new_inv

    @staticmethod
    def apply_event(
        avatar: Avatar,
        event: GameEvent,
        *,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
        elapsed_ticks: int = 0,
    ) -> str:
        """
        Applies a validated GameEvent struct to an Avatar model.
        Throws GameOverError if HP drops below or to 0.
        """
        avatar.hp += event.hp_change
        avatar.stamina += event.stamina_change
        avatar.mana += event.mana_change

        if event.game_over:
            avatar.hp = 0
            raise GameOverError(event.status_note or f"{avatar.name} has met their end.")

        if avatar.hp <= 0:
            avatar.hp = 0
            raise ProtagonistDownError(f"{avatar.name} has fallen! Game Over.")

        avatar.stamina = max(avatar.stamina, 0)
        avatar.mana = max(avatar.mana, 0)

        if event.new_status_effects:
            updated = list(avatar.status_effects or [])
            for raw_eff in event.new_status_effects:
                updated, _ = apply_status_effect(
                    updated,
                    raw_eff,
                    catalog=status_catalog,
                    elapsed_ticks=elapsed_ticks,
                    source_id="gm_event",
                )
            avatar.status_effects = updated

        if event.updated_inventory_items:
            RuleEngine._apply_inventory_updates(avatar, event.updated_inventory_items)

        if event.removed_inventory_item_ids:
            removed = event.removed_inventory_item_ids
            avatar.inventory = [item for item in avatar.inventory if item.get("id") not in removed]

        if event.new_inventory_items:
            RuleEngine._apply_inventory_additions(avatar, event.new_inventory_items)

        return event.narrative_description
