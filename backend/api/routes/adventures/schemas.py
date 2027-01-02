from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.core.banner_text import require_banner_text
from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.core.content_rules import CONTENT_GUIDELINES_MAX_LENGTH, normalize_content_guidelines
from backend.core.narrator_voices import normalize_voice
from backend.core.trailer_link import require_trailer_url
from backend.core.ui_theme import normalize_ui_theme
from backend.models.adventure_template import ORIGINAL_PROMPT_MAX_LENGTH, PREMISE_MAX_LENGTH
from backend.schemas.adventure import AdventureTemplateDebugResponse


class CreateAdventureTemplatePayload(BaseModel):
    """Payload for creating a new adventure. Backwards-compatible with previous tests (avatar_name optional)."""

    id: Optional[str] = None  # Client-side UUID optional; server will generate if missing
    title: str
    avatar_name: Optional[str] = None
    image_url: Optional[str] = None
    teaser: Optional[str] = None
    version: Optional[str] = None
    creator: Optional[str] = None
    copyright: Optional[str] = None
    license: Optional[str] = None
    license_url: Optional[str] = None
    age_rating: Optional[int] = None
    content_warnings: list[str] = Field(default_factory=list)
    language: Optional[str] = None
    original_prompt: Optional[str] = None
    premise: Optional[str] = Field(default=None, max_length=PREMISE_MAX_LENGTH)
    intro_text: Optional[str] = None
    rule_enforcement_mode: Optional[Literal["rpg", "story", "chat"]] = "rpg"
    sequence_progression_mode: Optional[Literal["linear", "dynamic"]] = "linear"
    generate_scene_images: bool = False
    generate_npc_images: bool = False
    generate_item_images: bool = False
    automatic_npc_voice_assignment: bool = True
    time_per_turn: int = 5
    pacing_minutes: Optional[int] = None
    max_time_per_turn: Optional[int] = None
    gm_time_control: bool = True
    max_memory_turns: int = 10
    clock_enabled: Optional[bool] = False
    time_system: Optional[str] = "calendar"
    time_config: Optional[dict[str, Any]] = None
    game_over_rules: Optional[dict[str, Any]] = None
    npc_conversations: Optional[dict[str, Any]] = None
    features: Optional[dict[str, Any]] = None
    selected_image_styles: Optional[list[dict[str, Any]]] = None
    selected_tone: Optional[dict[str, Any]] = None
    tts_director_notes: Optional[str] = None
    sequences: Optional[list[dict[str, Any]]] = None
    generation_strictness: Optional[Literal["strict", "creative"]] = "creative"
    # Advanced/import fields
    original_manifest: Optional[dict[str, Any]] = None
    automatic_cover_generation: Optional[bool] = False
    pacing: Optional[dict[str, Any]] = None
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    min_sequences: Optional[int] = None
    max_sequences: Optional[int] = None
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
    award_generation_enabled: bool = False
    min_awards: Optional[int] = None
    max_awards: Optional[int] = None
    can_damage_npcs: bool = True
    npcs_can_damage_protagonist: bool = True
    is_adventure_generator: bool = False
    cover_source_adventure_id: Optional[str] = None
    cover_source_adventure_name: Optional[str] = None
    cover_similarity_percent: int = 50
    allow_reuse_source_assets: bool = True
    skip_generation: Optional[bool] = False
    # Run a full validation after generation and auto-apply the top AI fix per finding.
    auto_validate_and_fix: bool = True

    @field_validator("title")
    @classmethod
    def validate_title_length(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("title is required")
        if len(cleaned) > 50:
            raise ValueError("title must be at most 50 characters")
        return cleaned

    @field_validator("version")
    @classmethod
    def validate_version_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 15:
            raise ValueError("version must be at most 15 characters")
        return value

    @field_validator("creator", "copyright", "license")
    @classmethod
    def validate_100_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 100:
            raise ValueError("length must be at most 100 characters")
        return value

    @field_validator("license_url")
    @classmethod
    def validate_license_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        if len(value) > 500:
            raise ValueError("license_url must be at most 500 characters")
        return value.strip()

    @field_validator("age_rating", mode="before")
    @classmethod
    def validate_age_rating(cls, value: Any) -> Optional[int]:
        return normalize_age_rating(value, strict=True)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def validate_content_warnings(cls, value: Any) -> list[str]:
        return normalize_content_warnings(value, strict=True)

    @field_validator("teaser")
    @classmethod
    def validate_teaser_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 300:
            raise ValueError("teaser must be at most 300 characters")
        return value

    @field_validator("original_prompt")
    @classmethod
    def validate_original_prompt_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > ORIGINAL_PROMPT_MAX_LENGTH:
            raise ValueError(
                f"original_prompt must be at most {ORIGINAL_PROMPT_MAX_LENGTH} characters"
            )
        return value

    @field_validator("intro_text")
    @classmethod
    def validate_intro_text_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 20000:
            raise ValueError("intro_text must be at most 20000 characters")
        return value

    @field_validator("tts_director_notes")
    @classmethod
    def validate_tts_director_notes_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 5000:
            raise ValueError("tts_director_notes must be at most 5000 characters")
        return value

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_legacy_styles(cls, v):
        if isinstance(v, list) and len(v) > 0 and isinstance(v[0], str):
            return [{"id": s, "name": s.capitalize()} for s in v]
        return v

    @field_validator("cover_similarity_percent")
    @classmethod
    def validate_cover_similarity(cls, value: int) -> int:
        return max(0, min(100, int(value)))

    @field_validator("max_containers")
    @classmethod
    def validate_max_containers(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(0, min(30, int(value)))

    @field_validator("min_containers")
    @classmethod
    def validate_min_containers(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(0, min(30, int(value)))

    @field_validator("max_text_logs")
    @classmethod
    def validate_max_text_logs(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(0, min(30, int(value)))

    @field_validator("min_text_logs")
    @classmethod
    def validate_min_text_logs(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(0, min(30, int(value)))

    @field_validator("min_scenes")
    @classmethod
    def validate_min_scenes(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(50, int(value)))

    @field_validator("max_scenes")
    @classmethod
    def validate_max_scenes(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(50, int(value)))

    @field_validator("min_quests")
    @classmethod
    def validate_min_quests(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(30, int(value)))

    @field_validator("max_quests")
    @classmethod
    def validate_max_quests(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(30, int(value)))

    @field_validator("min_items")
    @classmethod
    def validate_min_items(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(100, int(value)))

    @field_validator("max_items")
    @classmethod
    def validate_max_items(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(100, int(value)))

    @field_validator("min_awards")
    @classmethod
    def validate_min_awards(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(30, int(value)))

    @field_validator("max_awards")
    @classmethod
    def validate_max_awards(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        return max(1, min(30, int(value)))

    @model_validator(mode="after")
    def validate_scene_range(self) -> "CreateAdventureTemplatePayload":
        if (
            self.max_scenes is not None
            and self.min_scenes is not None
            and self.max_scenes < self.min_scenes
        ):
            raise ValueError("max_scenes must be greater than or equal to min_scenes")
        if (
            self.max_quests is not None
            and self.min_quests is not None
            and self.max_quests < self.min_quests
        ):
            raise ValueError("max_quests must be greater than or equal to min_quests")
        if (
            self.max_items is not None
            and self.min_items is not None
            and self.max_items < self.min_items
        ):
            raise ValueError("max_items must be greater than or equal to min_items")
        if (
            self.max_containers is not None
            and self.min_containers is not None
            and self.max_containers < self.min_containers
        ):
            raise ValueError("max_containers must be greater than or equal to min_containers")
        if (
            self.max_text_logs is not None
            and self.min_text_logs is not None
            and self.max_text_logs < self.min_text_logs
        ):
            raise ValueError("max_text_logs must be greater than or equal to min_text_logs")
        if (
            self.max_awards is not None
            and self.min_awards is not None
            and self.max_awards < self.min_awards
        ):
            raise ValueError("max_awards must be greater than or equal to min_awards")
        return self


class AdventureTemplateResponse(BaseModel):
    """Full adventure details returned to the client."""

    id: str
    title: str
    teaser: Optional[str] = None
    cover_appearance: Optional[str] = None
    version: Optional[str] = None
    creator: Optional[str] = None
    copyright: Optional[str] = None
    license: Optional[str] = None
    license_url: Optional[str] = None
    trailer_url: Optional[str] = None
    banner_text: Optional[str] = None
    age_rating: Optional[int] = None
    content_warnings: list[str] = Field(default_factory=list)
    content_guidelines: Optional[str] = None
    language: Optional[str] = None
    origin_id: Optional[str] = None

    rule_enforcement_mode: str
    sequence_progression_mode: str = "linear"
    dynamic_generation: Optional[dict[str, Any]] = None
    strict_rules: bool = True
    time_per_turn: int
    pacing_minutes: int
    max_time_per_turn: Optional[int] = None
    gm_time_control: bool = True
    max_memory_turns: int = 10
    clock_enabled: bool
    time_system: str = "calendar"
    time_config: Optional[dict[str, Any]] = None
    starting_timestamp: int = 0
    game_over_rules: Optional[dict[str, Any]]
    npc_conversations: Optional[dict[str, Any]] = None
    features: Optional[dict[str, Any]] = None
    selected_image_styles: Optional[list[dict[str, Any]]] = None
    selected_tone: Optional[dict[str, Any]] = None
    narrator_voice: Optional[dict[str, Any]] = None
    audio_tracks: Optional[list[dict[str, Any]]] = None
    title_track_id: Optional[str] = None
    intro_cutscene_id: Optional[str] = None
    win_cutscene_id: Optional[str] = None
    game_over_cutscene_id: Optional[str] = None
    audio_enabled: bool = True
    fast_travel_enabled: bool = True
    ui_theme: Optional[dict[str, Any]] = None
    original_prompt: Optional[str] = None
    premise: Optional[str] = None
    sequences: Optional[list[dict[str, Any]]] = None
    quests: Optional[list[dict[str, Any]]] = None
    awards: Optional[list[dict[str, Any]]] = None
    status_effects: Optional[list[dict[str, Any]]] = None
    is_completed: bool = False
    is_ready: bool = True
    creation_status: Optional[str] = None
    creation_error: Optional[str] = None
    image_url: Optional[str] = None
    is_adventure_generator: bool = False
    cover_source_adventure_id: Optional[str] = None
    cover_source_adventure_name: Optional[str] = None
    cover_similarity_percent: int = 50
    allow_reuse_source_assets: bool = True
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    container_generation_enabled: bool = True
    scripts_generation_enabled: bool = True
    scripts: list[dict[str, Any]] = Field(default_factory=list)
    init_script: Optional[str] = None
    min_containers: Optional[int] = None
    max_containers: Optional[int] = None
    text_log_generation_enabled: bool = True
    min_text_logs: Optional[int] = None
    max_text_logs: Optional[int] = None
    can_damage_npcs: bool = True
    npcs_can_damage_protagonist: bool = True

    @field_validator("ui_theme", mode="before")
    @classmethod
    def normalize_theme(cls, v):
        return normalize_ui_theme(v)

    @field_validator("age_rating", mode="before")
    @classmethod
    def clean_age_rating(cls, v: Any) -> Optional[int]:
        return normalize_age_rating(v, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def clean_content_warnings(cls, v: Any) -> list[str]:
        return normalize_content_warnings(v, strict=False)

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_legacy_styles(cls, v):
        if isinstance(v, list) and len(v) > 0 and isinstance(v[0], str):
            return [{"id": s, "name": s.capitalize()} for s in v]
        return v

    # GM Capabilities
    allow_dynamic_items: bool = False

    # Narrative Meta (User editable in Plot tab)
    plot: Optional[str] = None
    rules: Optional[str] = None
    intro_text: Optional[str] = None
    completed_condition: Optional[str] = None
    gameover_condition: Optional[str] = None
    completed_guard_expression: Optional[str] = None
    gameover_guard_expression: Optional[str] = None
    tts_director_notes: Optional[str] = None

    model_config = {"from_attributes": True}


class GameSessionResponse(BaseModel):
    """Summary of a game session (SessionState + linked entities)."""

    game_id: str
    template_id: Optional[str] = None
    adventure_id: Optional[str] = None
    avatar_id: str
    profile_image: Optional[str] = None
    adventure_title: str
    adventure_version: Optional[str] = None
    creator: Optional[str] = None
    copyright: Optional[str] = None
    license: Optional[str] = None
    license_url: Optional[str] = None
    image_url: Optional[str] = None
    scene_id: str
    current_scene_name: Optional[str] = None
    current_sequence_name: Optional[str] = None
    in_game_time: int
    is_ready: bool = True
    creation_status: Optional[str] = None
    creation_error: Optional[str] = None
    selected_tone: Optional[dict[str, Any]] = None
    progress: int = 0
    quest_count: int = 0
    completed_quest_count: int = 0
    award_count: int = 0
    earned_award_count: int = 0
    created_at: Optional[datetime] = None
    last_played_at: Optional[datetime] = None
    status: str = "active"
    status_note: Optional[str] = None
    copied_from_id: Optional[str] = None
    max_memory_turns: Optional[int] = 10
    enable_history_compression: Optional[bool] = True
    silent_protagonist: Optional[bool] = False
    is_legacy_format: bool = False
    rule_enforcement_mode: Optional[str] = "rpg"
    selected_image_styles: Optional[list[dict[str, Any]]] = None

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_session_image_styles(cls, v):
        if isinstance(v, list):
            res = []
            for item in v:
                if isinstance(item, str):
                    res.append({"id": item, "name": item.replace("-", " ").title()})
                elif isinstance(item, dict):
                    res.append(item)
            return res
        return v


class AdventureTemplateSummaryResponse(BaseModel):
    """Summary of an adventure template for management views."""

    template_id: str
    title: str
    teaser: Optional[str] = None
    version: Optional[str] = None
    creator: Optional[str] = None
    copyright: Optional[str] = None
    license: Optional[str] = None
    license_url: Optional[str] = None
    trailer_url: Optional[str] = None
    banner_text: Optional[str] = None
    age_rating: Optional[int] = None
    content_warnings: list[str] = Field(default_factory=list)
    language: Optional[str] = None
    image_url: Optional[str] = None
    is_ready: bool = True
    creation_status: Optional[str] = None
    creation_error: Optional[str] = None
    selected_tone: Optional[dict[str, Any]] = None
    progress: int = 0
    quest_count: int = 0
    completed_quest_count: int = 0
    active_game_id: Optional[str] = None
    has_active_session: bool = False
    last_played_at: Optional[datetime] = None
    # Title track (optional), played while the library tile is hovered.
    preview_audio_url: Optional[str] = None
    scene_id: Optional[str] = None
    current_scene_name: Optional[str] = None
    origin_id: Optional[str] = None
    is_adventure_generator: bool = False
    cover_source_adventure_id: Optional[str] = None
    cover_source_adventure_name: Optional[str] = None
    has_update: bool = False
    available_version: Optional[str] = None
    # Where the update comes from: "local" (/adventures file) or "library" (adventure browser).
    update_source: Optional[str] = None
    has_sequences: bool = True
    is_legacy_format: bool = False
    # Manifest version below DEPRECATED_BELOW_VERSION: still playable, shown as deprecated.
    is_deprecated: bool = False
    # Manifest format version as stored in the adventure (e.g. "1.3.1").
    format_version: Optional[str] = None
    # Manifest newer than this engine's CURRENT_VERSION: playable after an explicit warning.
    engine_outdated: bool = False
    can_start: bool = True
    rule_enforcement_mode: Optional[str] = "rpg"
    sequence_progression_mode: Optional[str] = "linear"
    dynamic_generation: Optional[dict[str, Any]] = None
    selected_image_styles: Optional[list[dict[str, Any]]] = None

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("age_rating", mode="before")
    @classmethod
    def clean_age_rating(cls, v: Any) -> Optional[int]:
        return normalize_age_rating(v, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def clean_content_warnings(cls, v: Any) -> list[str]:
        return normalize_content_warnings(v, strict=False)

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_template_image_styles(cls, v):
        if isinstance(v, list):
            res = []
            for item in v:
                if isinstance(item, str):
                    res.append({"id": item, "name": item.replace("-", " ").title()})
                elif isinstance(item, dict):
                    res.append(item)
            return res
        return v


class ImportCheckItem(BaseModel):
    title: str
    origin_id: Optional[str] = None
    already_exists: bool
    existing_template_id: Optional[str] = None


class ImportCheckResponse(BaseModel):
    available_imports: list[ImportCheckItem]


class ChatRequest(BaseModel):
    content: str
    auto_visualize: bool = False
    language: Optional[str] = None


class TerminalEpilogueRequest(BaseModel):
    language: Optional[str] = None


class TerminalEpilogueResponse(BaseModel):
    content: Optional[str] = None
    # The ending card chat message (role ``adventure_ending``), saved after the epilogue.
    ending: Optional[dict[str, Any]] = None
    game_over: bool = False
    game_completed: bool = False
    status_note: Optional[str] = None
    input_locked: bool = False
    pending_terminal_epilogue: bool = False


class TranslateTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000)
    language: Optional[str] = Field(default=None, max_length=50)


class TranslateTextResponse(BaseModel):
    translated_text: str
    language: str


class LookupWordRequest(BaseModel):
    word: str = Field(..., min_length=1, max_length=120)
    sentence: str = Field(..., min_length=1, max_length=2000)
    target_language: str = Field(..., min_length=1, max_length=50)


class LookupWordResponse(BaseModel):
    word: str
    meaning: str
    base_form: str
    part_of_speech: str
    target_language: str


class ChatResponse(BaseModel):
    messages: list[dict[str, Any]]
    # True when `message_limit` cut off older messages (GET /{game_id}/chat/history loads them).
    has_more_messages: bool = False
    # Sequence id -> title of the chapters the chat reached (chapter dividers in the story feed).
    sequence_titles: dict[str, str] = Field(default_factory=dict)
    # Same chapters with what the chat's chapter banner shows: {title, order, description, dynamic}.
    sequence_details: dict[str, dict[str, Any]] = Field(default_factory=dict)
    sheet: dict[str, Any]
    combat: Optional[dict[str, Any]] = None
    map_data: Optional[dict[str, Any]] = None
    nodes: Optional[dict[str, Any]] = None
    entities: Optional[list[dict[str, Any]]] = None
    npc_metadata: Optional[dict[str, Any]] = None
    # id -> display name of every session entity, for ##ID references in texts.
    entity_names: Optional[dict[str, str]] = None
    image_url: Optional[str] = None
    adventure_image: Optional[str] = None
    quests: Optional[list[dict[str, Any]]] = None
    awards: Optional[list[dict[str, Any]]] = None
    status_effects: Optional[list[dict[str, Any]]] = None
    active_sequence: Optional[dict[str, Any]] = None
    # Current scene/sequence: the story feed marks scene/chapter changes with a divider.
    scene_id: Optional[str] = None
    sequence_id: Optional[str] = None
    is_completed: bool = False
    game_over: bool = False
    game_completed: bool = False
    status_note: Optional[str] = None
    input_locked: bool = False
    pending_terminal_epilogue: bool = False
    prompt_suggestions: list[str] = Field(default_factory=list)
    world_memories: Optional[list[dict[str, Any]]] = Field(default_factory=list)
    world_rumors: Optional[list[dict[str, Any]]] = Field(default_factory=list)
    is_legacy_format: bool = False
    full_world: Optional[AdventureTemplateDebugResponse] = None
    # Choice dialog opened by a script (tw.dialog.choose) that awaits the player's answer.
    pending_dialog: Optional[dict[str, Any]] = None
    # Script audio (tw.audio): what to play now and whether its track is rendered yet.
    audio: Optional[dict[str, Any]] = None
    # Next cut-scene to show (chapter intro or tw.cutscene.play), see engine/cutscenes/queue.py.
    cutscene: Optional[dict[str, Any]] = None


class AdventureTemplateImportPayload(BaseModel):
    url: Optional[str] = None
    file_path: Optional[str] = None
    content: Optional[dict[str, Any]] = None
    rule_enforcement_mode: Optional[str] = None


class SuggestPromptRequest(BaseModel):
    target_type: Literal["cover", "scene", "npc", "object", "protagonist"]
    target_id: str
    apply_appearance: bool = True


class SuggestPromptResponse(BaseModel):
    suggested_prompt: str


class EnhancePromptRequest(BaseModel):
    prompt: str
    target_type: Optional[Literal["cover", "scene", "npc", "object", "protagonist"]] = None
    target_id: Optional[str] = None
    apply_appearance: bool = True
    appearance: Optional[str] = None


class EnhancePromptResponse(BaseModel):
    enhanced_prompt: str


class StoryIdeaSuggestionRequest(BaseModel):
    title: Optional[str] = None
    story_idea: Optional[str] = None
    selected_tone: Optional[dict[str, Any]] = None
    rule_enforcement_mode: Literal["rpg", "story", "chat"] = "story"
    language: Optional[str] = None


class StoryIdeaSuggestionResponse(BaseModel):
    title: str
    story_idea: str

    @field_validator("title")
    @classmethod
    def validate_title_length(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("title is required")
        return cleaned[:50]


class AdventureTemplateUpdate(BaseModel):
    """Payload for partial updates to an adventure template."""

    title: Optional[str] = None
    teaser: Optional[str] = None
    cover_appearance: Optional[str] = Field(default=None, max_length=300)
    version: Optional[str] = None
    creator: Optional[str] = None
    copyright: Optional[str] = None
    license: Optional[str] = None
    license_url: Optional[str] = None
    trailer_url: Optional[str] = None
    banner_text: Optional[str] = None
    age_rating: Optional[int] = None
    content_warnings: Optional[list[str]] = None
    content_guidelines: Optional[str] = Field(
        default=None, max_length=CONTENT_GUIDELINES_MAX_LENGTH
    )
    language: Optional[str] = None
    intro_text: Optional[str] = None
    original_prompt: Optional[str] = None
    premise: Optional[str] = Field(default=None, max_length=PREMISE_MAX_LENGTH)
    rule_enforcement_mode: Optional[Literal["rpg", "story", "chat"]] = None
    sequence_progression_mode: Optional[Literal["linear", "dynamic"]] = None
    dynamic_generation: Optional[dict[str, Any]] = None
    time_per_turn: Optional[int] = None
    pacing_minutes: Optional[int] = None
    clock_enabled: Optional[bool] = None
    generate_scene_images: Optional[bool] = None
    generate_npc_images: Optional[bool] = None
    generate_item_images: Optional[bool] = None
    selected_image_styles: Optional[list[dict[str, Any]]] = None
    selected_tone: Optional[dict[str, Any]] = None
    narrator_voice: Optional[dict[str, Any]] = None
    audio_enabled: Optional[bool] = None
    fast_travel_enabled: Optional[bool] = None
    ui_theme: Optional[dict[str, Any]] = None
    min_scenes: Optional[int] = None
    max_scenes: Optional[int] = None
    container_generation_enabled: Optional[bool] = None
    scripts_generation_enabled: Optional[bool] = None
    scripts: Optional[list[dict[str, Any]]] = None
    init_script: Optional[str] = None
    max_containers: Optional[int] = None
    award_generation_enabled: Optional[bool] = None
    min_awards: Optional[int] = None
    max_awards: Optional[int] = None
    awards: Optional[list[dict[str, Any]]] = None
    status_effects: Optional[list[dict[str, Any]]] = None
    sequences: Optional[list[dict[str, Any]]] = None
    quests: Optional[list[dict[str, Any]]] = None
    min_quests: Optional[int] = None
    max_quests: Optional[int] = None
    quest_generation_enabled: Optional[bool] = None
    plot: Optional[str] = None
    rules: Optional[str] = None
    completed_condition: Optional[str] = None
    gameover_condition: Optional[str] = None
    completed_guard_expression: Optional[str] = None
    gameover_guard_expression: Optional[str] = None
    tts_director_notes: Optional[str] = None
    creation_error: Optional[str] = None
    strict_rules: Optional[bool] = None
    game_over_rules: Optional[dict[str, Any]] = None
    npc_conversations: Optional[dict[str, Any]] = None
    features: Optional[dict[str, Any]] = None
    selected_style_id: Optional[str] = None
    selected_tone_id: Optional[str] = None
    time_system: Optional[str] = None
    time_config: Optional[dict[str, Any]] = None
    max_time_per_turn: Optional[int] = None
    gm_time_control: Optional[bool] = None
    max_memory_turns: Optional[int] = None
    allow_dynamic_items: Optional[bool] = None
    can_damage_npcs: Optional[bool] = None
    npcs_can_damage_protagonist: Optional[bool] = None
    is_adventure_generator: Optional[bool] = None

    @field_validator("title")
    @classmethod
    def validate_title_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title cannot be empty")
        if len(cleaned) > 50:
            raise ValueError("title must be at most 50 characters")
        return cleaned

    @field_validator("version")
    @classmethod
    def validate_version_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 15:
            raise ValueError("version must be at most 15 characters")
        return value

    @field_validator("creator", "copyright", "license")
    @classmethod
    def validate_100_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 100:
            raise ValueError("length must be at most 100 characters")
        return value

    @field_validator("license_url")
    @classmethod
    def validate_license_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        if len(value) > 500:
            raise ValueError("license_url must be at most 500 characters")
        return value.strip()

    @field_validator("trailer_url")
    @classmethod
    def validate_trailer_url(cls, value: Optional[str]) -> Optional[str]:
        return require_trailer_url(value)

    @field_validator("banner_text")
    @classmethod
    def validate_banner_text(cls, value: Optional[str]) -> Optional[str]:
        return require_banner_text(value)

    @field_validator("age_rating", mode="before")
    @classmethod
    def validate_age_rating(cls, value: Any) -> Optional[int]:
        return normalize_age_rating(value, strict=True)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def validate_content_warnings(cls, value: Any) -> Optional[list[str]]:
        if value is None:
            return None
        return normalize_content_warnings(value, strict=True)

    @field_validator("content_guidelines", mode="after")
    @classmethod
    def validate_content_guidelines(cls, value: Optional[str]) -> Optional[str]:
        return normalize_content_guidelines(value)

    @field_validator("teaser")
    @classmethod
    def validate_teaser_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 300:
            raise ValueError("teaser must be at most 300 characters")
        return value

    @field_validator("original_prompt")
    @classmethod
    def validate_original_prompt_length(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > ORIGINAL_PROMPT_MAX_LENGTH:
            raise ValueError(
                f"original_prompt must be at most {ORIGINAL_PROMPT_MAX_LENGTH} characters"
            )
        return value

    @field_validator("plot", "rules", "tts_director_notes")
    @classmethod
    def validate_5k_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 5000:
            raise ValueError("length must be at most 5000 characters")
        return value

    @field_validator("intro_text")
    @classmethod
    def validate_20k_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 20000:
            raise ValueError("length must be at most 20000 characters")
        return value

    @field_validator(
        "completed_condition",
        "gameover_condition",
        "completed_guard_expression",
        "gameover_guard_expression",
    )
    @classmethod
    def validate_2k_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if len(value) > 2000:
            raise ValueError("length must be at most 2000 characters")
        return value

    @field_validator("ui_theme", mode="before")
    @classmethod
    def normalize_theme(cls, v):
        return normalize_ui_theme(v)

    @field_validator("age_rating", mode="before")
    @classmethod
    def clean_age_rating(cls, v: Any) -> Optional[int]:
        return normalize_age_rating(v, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def clean_content_warnings(cls, v: Any) -> list[str]:
        return normalize_content_warnings(v, strict=False)

    @field_validator("selected_tone", mode="before")
    @classmethod
    def parse_legacy_tone(cls, v):
        if isinstance(v, str):
            return {"id": v, "name": v.capitalize()}
        return v

    @field_validator("selected_image_styles", mode="before")
    @classmethod
    def parse_legacy_styles(cls, v):
        if isinstance(v, list) and len(v) > 0 and isinstance(v[0], str):
            return [{"id": s, "name": s.capitalize()} for s in v]
        return v

    @field_validator("narrator_voice", mode="before")
    @classmethod
    def clean_narrator_voice(cls, v):
        return normalize_voice(v)


class TraitGenerationRequest(BaseModel):
    target_type: Literal["npc", "protagonist"]
    name: str
    description: str
    adventure_theme: Optional[str] = None
    target_field: Optional[Literal["goal", "character"]] = None


class TraitGenerationResponse(BaseModel):
    goal: str
    character: str


class QuestDescriptionGenerationRequest(BaseModel):
    title: str
    is_main: bool
    other_quests: list[dict] = []


class QuestDescriptionGenerationResponse(BaseModel):
    description: str


class QuestGenerationRequest(BaseModel):
    is_main: bool
    other_quests: list[dict] = []


class QuestGenerationResponse(BaseModel):
    title: str
    description: str


class TemplateFieldGenerationRequest(BaseModel):
    field: Literal[
        "plot",
        "rules",
        "intro_text",
        "completed_condition",
        "gameover_condition",
        "tts_director_notes",
    ]
    title: Optional[str] = None
    original_prompt: Optional[str] = None
    plot: Optional[str] = None
    rules: Optional[str] = None
    intro_text: Optional[str] = None
    completed_condition: Optional[str] = None
    gameover_condition: Optional[str] = None
    tts_director_notes: Optional[str] = None


class TemplateFieldGenerationResponse(BaseModel):
    generated_text: str


class PremiseGenerationRequest(BaseModel):
    """Draft request for a premise; unsaved editor values win over the stored ones. The source
    is the plot and the chapters, never the story text (docs/specs/gm_context.md)."""

    title: Optional[str] = None
    plot: Optional[str] = Field(default=None, max_length=5000)
    language: Optional[str] = None


class PremiseGenerationResponse(BaseModel):
    generated_text: str


class BiographyGenerationRequest(BaseModel):
    target_type: Literal["npc", "protagonist"]
    name: str
    goal: str
    character: str
    adventure_theme: Optional[str] = None


class BiographyGenerationResponse(BaseModel):
    description: str


class SceneDescriptionGenerationRequest(BaseModel):
    name: str
    adventure_theme: Optional[str] = None


class SceneDescriptionGenerationResponse(BaseModel):
    description: str


class AIValidationFindingItem(BaseModel):
    """One row inside the AI validation response wrapper."""

    severity: str
    code: str
    message: str
    location: Optional[str] = None
    context: Optional[dict[str, Any]] = None


class AIValidationResponse(BaseModel):
    """Top-level wrapper returned by the AI validation pass.

    Always a single object — not a bare list — because litellm / DeepSeek /
    Claude only support ``response_format`` on object schemas.
    """

    findings: list[AIValidationFindingItem] = []


# ---------------------------------------------------------------------------
# AI fix-suggestion response models
# ---------------------------------------------------------------------------


class AISuggestFixProposalPatch(BaseModel):
    """Single raw patch inside one AI-generated fix proposal."""

    target_type: str
    target_id: Optional[str] = None
    description: Optional[str] = None
    field_updates: dict[str, Any] = Field(default_factory=dict)


class AISuggestFixProposal(BaseModel):
    title: str
    summary: str
    rationale: Optional[str] = None
    patches: list[AISuggestFixProposalPatch] = Field(default_factory=list)


class AISuggestFixWrapperResponse(BaseModel):
    """Top-level wrapper for AI fix suggestions.

    The AI is asked to emit up to 3 proposals; we always wrap in an object so
    response_format=json_object works across all providers.
    """

    proposals: list[AISuggestFixProposal] = Field(default_factory=list)


class ScriptValidateRequest(BaseModel):
    code: str
    trigger: Optional[str] = None
    target: Optional[str] = None


class ScriptValidateResponse(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class FeatureEstimateRequest(BaseModel):
    """Draft feature switches to estimate the token budget with (None = all auto)."""

    features: Optional[dict[str, str]] = None
