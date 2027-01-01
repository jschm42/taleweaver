from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.models.adventure_template import ORIGINAL_PROMPT_MAX_LENGTH, PREMISE_MAX_LENGTH


class QuestSchema(BaseModel):
    id: str
    title: str
    description: str
    goal: str
    impact: str = ""
    exp_reward: int
    status: Literal["open", "completed", "failed"] = "open"
    required_item_id: Optional[str] = ""
    required_scene_id: Optional[str] = ""
    required_defeated_npc_id: Optional[str] = ""
    guard_expression: Optional[str] = ""
    # Chapter the quest belongs to; the GM sees it from that chapter on (docs/specs/gm_context.md).
    sequence_id: Optional[str] = ""


class SoftRuleSchema(BaseModel):
    id: str
    condition: str
    script: Optional[str] = ""
    text: Optional[str] = ""
    guard_expression: Optional[str] = ""
    max_triggers: Optional[int] = None


class SequenceScriptSchema(BaseModel):
    id: str
    name: Optional[str] = ""
    trigger: Literal[
        "on_enter_scene",
        "on_interact",
        "on_turn_start",
        "on_turn_end",
        "on_logic_pass_done",
        "on_narration_done",
        "on_time_reached",
        "on_respawn",
        "on_rest",
        "on_conversation_heard",
        "on_enter_section",
        "on_leave_section",
    ]
    target_id: Optional[str] = ""
    code: str = ""
    description: Optional[str] = ""


class SequenceSchema(BaseModel):
    id: str
    order: int
    title: str
    description: Optional[str] = ""
    walkthrough: Optional[str] = ""
    # Secret GM notes for this chapter only (docs/specs/gm_context.md).
    gm_brief: Optional[str] = ""
    end_condition: Optional[str] = ""
    required_item_id: Optional[str] = ""
    required_scene_id: Optional[str] = ""
    required_defeated_npc_id: Optional[str] = ""
    activation_scene_id: Optional[str] = ""
    # Must be true for the activation scene to start the chapter (dynamic progression).
    activation_guard_expression: Optional[str] = ""
    guard_expression: Optional[str] = ""
    completion_guard_expression: Optional[str] = ""
    exp_reward: Optional[int] = 50
    on_start_sequence_script: Optional[str] = ""
    on_start_sequence_text: Optional[str] = ""
    # Cut-scene of the adventure's library shown when the chapter starts (engine/cutscenes).
    start_cutscene_id: Optional[str] = ""
    on_end_sequence_script: Optional[str] = ""
    on_end_sequence_text: Optional[str] = ""
    # Helper functions/constants (like init_script) available to every script run.
    helpers_script: Optional[str] = ""
    soft_rules: list[SoftRuleSchema] = Field(default_factory=list)
    scripts: list[SequenceScriptSchema] = Field(default_factory=list)


class AwardSchema(BaseModel):
    key: str
    title: str
    description: str
    tier: Literal["bronze", "silver", "gold", "negative"]
    requirement: str
    is_earned: bool = False
    required_item_id: Optional[str] = ""
    required_scene_id: Optional[str] = ""
    required_defeated_npc_id: Optional[str] = ""
    guard_expression: Optional[str] = ""
    sequence_id: Optional[str] = ""


class AdventureTemplateBase(BaseModel):
    title: str = Field(..., max_length=50)
    image_url: Optional[str] = None
    teaser: Optional[str] = Field(None, max_length=300)
    version: Optional[str] = Field(None, max_length=15)
    creator: Optional[str] = Field(None, max_length=100)
    copyright: Optional[str] = Field(None, max_length=100)
    license: Optional[str] = Field(None, max_length=100)
    license_url: Optional[str] = Field(None, max_length=500)
    age_rating: Optional[int] = None
    content_warnings: list[str] = Field(default_factory=list)
    content_guidelines: Optional[str] = Field(None, max_length=1000)
    original_prompt: Optional[str] = Field(None, max_length=ORIGINAL_PROMPT_MAX_LENGTH)
    premise: Optional[str] = Field(None, max_length=PREMISE_MAX_LENGTH)
    rule_enforcement_mode: Optional[Literal["rpg", "story", "chat"]] = "rpg"
    sequence_progression_mode: Optional[Literal["linear", "dynamic"]] = "linear"
    generation_strictness: Optional[Literal["strict", "creative"]] = "creative"
    time_per_turn: Optional[int] = 5
    pacing_minutes: Optional[int] = 5
    max_time_per_turn: Optional[int] = None
    gm_time_control: Optional[bool] = True
    max_memory_turns: Optional[int] = 10
    clock_enabled: Optional[bool] = False
    time_system: Optional[str] = "calendar"
    time_config: Optional[dict[str, Any]] = None

    generate_npc_images: bool = True
    generate_item_images: bool = True
    generate_scene_images: bool = True
    automatic_cover_generation: bool = True

    selected_image_styles: Optional[list[dict[str, Any]]] = None
    selected_tone: Optional[dict[str, Any]] = None
    game_over_rules: Optional[dict[str, Any]] = None
    npc_conversations: Optional[dict[str, Any]] = None
    quests: Optional[list[QuestSchema]] = None
    awards: Optional[list[AwardSchema]] = None
    is_completed: bool = False
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    container_generation_enabled: bool = True
    scripts_generation_enabled: bool = True
    scripts: Optional[list[dict[str, Any]]] = None
    init_script: Optional[str] = None
    min_sequences: Optional[int] = None
    max_sequences: Optional[int] = 15
    sequences: Optional[list[SequenceSchema]] = None
    min_containers: Optional[int] = None
    max_containers: Optional[int] = None
    text_log_generation_enabled: bool = True
    min_text_logs: Optional[int] = None
    max_text_logs: Optional[int] = None

    award_generation_enabled: bool = True
    min_awards: Optional[int] = None
    max_awards: Optional[int] = None
    quest_generation_enabled: bool = True
    min_quests: Optional[int] = None
    max_quests: Optional[int] = None
    is_adventure_generator: bool = False

    # Narrative Meta (User editable in Plot tab)
    plot: Optional[str] = None
    rules: Optional[str] = None
    intro_text: Optional[str] = None
    completed_condition: Optional[str] = None
    gameover_condition: Optional[str] = None
    completed_guard_expression: Optional[str] = None
    gameover_guard_expression: Optional[str] = None
    tts_director_notes: Optional[str] = None

    # GM Capabilities
    allow_dynamic_items: Optional[bool] = False


class AdventureTemplateCreate(AdventureTemplateBase):
    pass


class AdventureTemplateUpdate(BaseModel):
    title: Optional[str] = None
    teaser: Optional[str] = Field(None, max_length=300)
    version: Optional[str] = Field(None, max_length=15)
    creator: Optional[str] = Field(None, max_length=100)
    copyright: Optional[str] = Field(None, max_length=100)
    license: Optional[str] = Field(None, max_length=100)
    license_url: Optional[str] = Field(None, max_length=500)
    age_rating: Optional[int] = None
    content_warnings: Optional[list[str]] = None
    content_guidelines: Optional[str] = Field(None, max_length=1000)
    original_prompt: Optional[str] = Field(None, max_length=ORIGINAL_PROMPT_MAX_LENGTH)
    premise: Optional[str] = Field(None, max_length=PREMISE_MAX_LENGTH)
    rule_enforcement_mode: Optional[Literal["rpg", "story", "chat", "strict"]] = None
    sequence_progression_mode: Optional[Literal["linear", "dynamic"]] = None
    generation_strictness: Optional[Literal["strict", "creative"]] = None
    time_per_turn: Optional[int] = None
    pacing_minutes: Optional[int] = None
    max_time_per_turn: Optional[int] = None
    gm_time_control: Optional[bool] = None
    max_memory_turns: Optional[int] = None
    clock_enabled: Optional[bool] = None
    time_system: Optional[str] = None
    time_config: Optional[dict[str, Any]] = None
    selected_image_styles: Optional[list[dict[str, Any]]] = None
    selected_tone: Optional[dict[str, Any]] = None
    game_over_rules: Optional[dict[str, Any]] = None
    npc_conversations: Optional[dict[str, Any]] = None
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    container_generation_enabled: Optional[bool] = None
    scripts_generation_enabled: Optional[bool] = None
    scripts: Optional[list[dict[str, Any]]] = None
    init_script: Optional[str] = None
    min_sequences: Optional[int] = None
    max_sequences: Optional[int] = None
    sequences: Optional[list[SequenceSchema]] = None
    min_containers: Optional[int] = None
    max_containers: Optional[int] = None
    text_log_generation_enabled: Optional[bool] = None
    min_text_logs: Optional[int] = None
    max_text_logs: Optional[int] = None
    award_generation_enabled: Optional[bool] = None
    min_awards: Optional[int] = None
    max_awards: Optional[int] = None
    awards: Optional[list[AwardSchema]] = None
    quest_generation_enabled: Optional[bool] = None
    min_quests: Optional[int] = None
    max_quests: Optional[int] = None
    quests: Optional[list[QuestSchema]] = None
    is_adventure_generator: Optional[bool] = None

    # Editable Narrative Meta
    plot: Optional[str] = None
    rules: Optional[str] = None
    intro_text: Optional[str] = None
    completed_condition: Optional[str] = None
    gameover_condition: Optional[str] = None
    completed_guard_expression: Optional[str] = None
    gameover_guard_expression: Optional[str] = None
    tts_director_notes: Optional[str] = None

    # GM Capabilities
    allow_dynamic_items: Optional[bool] = None

    # Status and Warnings
    creation_error: Optional[str] = None

    # Extra fields for frontend convenience
    selected_style_id: Optional[str] = None
    selected_tone_id: Optional[str] = None

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("age_rating", mode="before")
    @classmethod
    def validate_age_rating(cls, v: Any) -> Optional[int]:
        return normalize_age_rating(v, strict=True)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def validate_content_warnings(cls, v: Any) -> Optional[list[str]]:
        if v is None:
            return None
        return normalize_content_warnings(v, strict=True)

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_legacy_styles(cls, v):
        if isinstance(v, list) and len(v) > 0 and isinstance(v[0], str):
            return [{"id": s, "name": s.capitalize()} for s in v]
        return v


class AdventureTemplateInDBBase(AdventureTemplateBase):
    id: str
    model_config = {"from_attributes": True}


class AdventureTemplate(AdventureTemplateInDBBase):
    pass


class AdventureTemplateDebugResponse(BaseModel):
    adventure: dict[str, Any]
    # Read-only view of the preselected character (older editor code reads it).
    protagonist: Optional[dict[str, Any]] = None
    # The adventure's characters (full sheets, items as ids); the roster in editing order.
    characters: list[dict[str, Any]] = Field(default_factory=list)
    scenes: list[dict[str, Any]]
    npcs: list[dict[str, Any]]
    objects: list[dict[str, Any]]
    exits: list[dict[str, Any]]
    entities_all: Optional[list[dict[str, Any]]] = None


class GeneratorSurprisePresetRequest(BaseModel):
    available_tones: Optional[list[str]] = None
    available_styles: Optional[list[str]] = None
    language: Optional[str] = None


class GeneratorSurprisePresetResponse(BaseModel):
    title: str = Field(..., max_length=50)
    story_idea: str
    selected_tone: Optional[str] = None
    selected_style: Optional[str] = None
    rule_enforcement_mode: Literal["rpg", "story", "chat"] = "story"
    generation_strictness: Literal["strict", "creative"] = "creative"
    generate_scene_images: bool = True
    generate_npc_images: bool = True
    generate_item_images: bool = True
    clock_enabled: bool = True
    time_system: Literal["calendar", "units"] = "calendar"
    day_label: str = "Day"
    initial_day: int = 1
    start_time: str = "08:00"
    time_format: Literal["24h", "12h"] = "24h"
    pacing_minutes: int = 5
    unit_name: str = "Units"
    initial_units: int = 0
    units_per_turn: int = 1
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    min_quests: Optional[int] = None
    max_quests: Optional[int] = None
