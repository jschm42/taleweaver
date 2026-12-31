from typing import Any, Optional

import uuid6
from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, validates

from backend.core.banner_text import normalize_banner_text
from backend.core.trailer_link import normalize_trailer_url
from backend.models.base import Base, TimestampMixin

# Maximum length of the Story Idea (original_prompt) a user can submit.
ORIGINAL_PROMPT_MAX_LENGTH = 50000
# Maximum length of the premise (the setting frame the Game Master gets instead of the plot).
PREMISE_MAX_LENGTH = 2000


class GenerationCancelledError(Exception):
    """Raised when the user cancels a background generation task."""


# Backward-compatible alias for existing importers.
GenerationCancelled = GenerationCancelledError


class AdventureTemplate(Base, TimestampMixin):
    __tablename__ = "adventure_templates"
    __table_args__ = (Index("ix_adventure_templates_owner_id", "owner_id"),)

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid6.uuid7())
    )
    owner_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(50), nullable=False)
    teaser: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    cover_appearance: Mapped[Optional[str]] = mapped_column(
        String(300), nullable=True
    )  # Visual keywords for the cover image
    version: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    origin_id: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )  # Stable adventure identity (UUID) across export/import/update
    cover_source_adventure_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    cover_source_adventure_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    cover_similarity_percent: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    allow_reuse_source_assets: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Configuration / Rules
    strict_rules: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rule_enforcement_mode: Mapped[str] = mapped_column(String(16), default="strict", nullable=False)
    time_per_turn: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    pacing_minutes: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_time_per_turn: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    # Whether the GM (Pass 1) may change the in-game time, e.g. "the search took 20 minutes".
    gm_time_control: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default="1"
    )
    clock_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_memory_turns: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    time_system: Mapped[str] = mapped_column(String(20), default="calendar", nullable=False)
    time_config: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    generate_scene_images: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    generate_npc_images: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    generate_item_images: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    selected_image_styles: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(
        JSON, nullable=True
    )
    selected_tone: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # How the GM narrates: {id, name, instruction, sample} (see core/narrator_voices.py)
    narrator_voice: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Audio library: generated or uploaded tracks that scenes pick (engine/audio/audio_library.py).
    audio_tracks: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # Optional title track: a library track played while the adventure's library tile is hovered.
    title_track_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # Author switch for scene audio; script audio (tw.audio) is not affected.
    audio_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default="1"
    )
    # Cut-scenes: slide shows for chapter starts and tw.cutscene.play (engine/cutscenes/library.py).
    cutscenes: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # Cut-scene of the library shown right after a new session starts (before chapter 1's).
    intro_cutscene_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    # Cut-scene of the library shown when the adventure is won (before the ending card).
    win_cutscene_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    # Cut-scene of the library shown on game over (before the ending card).
    game_over_cutscene_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    # World sections (regions) that group the scenes; None = no sections (engine/world/sections.py).
    # Selectable heroes (docs/specs/selectable_protagonists.md): extra presets next to the
    # template avatar, the selection settings and the starting kit's tag extras.
    character_presets: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    character_selection: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    starting_kit_extras: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    world_sections: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # The drawn world map as a grid of image tiles (engine/world/world_map_layout.py).
    world_map_layout: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Whether the player may fast travel to unlocked fast travel points (engine/rules/fast_travel.py).
    fast_travel_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default="1"
    )
    # Dialog skin chosen by the author: {"skin": <id>, "accent": "#rrggbb"} (see core/ui_theme.py)
    ui_theme: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    game_over_rules: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # NPC conversations: {"chatter": "OFF|RARE|NORMAL|LIVELY", "gossip": bool}; None = all off
    # (see engine/conversations/settings.py).
    npc_conversations: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Feature module switches: {feature_id: "on" | "off"}; absent = auto (see engine/features).
    features: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    quests: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Status
    is_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    creation_status: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    creation_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    generation_logs: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # The create request, kept until the generation succeeds ("Edit & retry" of a failed one).
    generation_request: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Metadata
    original_manifest: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Generation Constraints
    min_scenes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_scenes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    container_generation_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    scripts_generation_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_containers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_containers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    min_items: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_items: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    text_log_generation_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_text_logs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_text_logs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)

    # New Concept Fields
    plot: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    rules: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    intro_text: Mapped[Optional[str]] = mapped_column(String(20000), nullable=True)
    completed_condition: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    gameover_condition: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    completed_guard_expression: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    gameover_guard_expression: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    tts_director_notes: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    original_prompt: Mapped[Optional[str]] = mapped_column(
        String(ORIGINAL_PROMPT_MAX_LENGTH), nullable=True
    )
    # The Game Master's setting frame (no future twists); the plot and the story text never reach
    # the GM prompt (engine/adventures/premise.py, docs/specs/gm_context.md).
    premise: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    starting_timestamp: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )  # Minutes from Day 1, 00:00
    allow_dynamic_items: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_damage_npcs: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    npcs_can_damage_protagonist: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Award System
    awards: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # Declarative status effect catalog (manifest format 1.7.0)
    status_effects: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    award_generation_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_awards: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_awards: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    quest_generation_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_quests: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    max_quests: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    # Adventure Generator Mode
    is_adventure_generator: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Sequences
    sequences: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    generation_strictness: Mapped[str] = mapped_column(
        String(20), default="creative", nullable=False
    )

    # Creator, Copyright, License Metadata
    creator: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    copyright: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    license: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    license_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # YouTube video shown as the Trailer button on the adventure's card.
    trailer_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # Short note on the corner ribbon of the card, e.g. "In development".
    banner_text: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    age_rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    content_warnings: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    # The author's own content rules, injected with the age rating into every LLM text for players.
    content_guidelines: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    @validates("trailer_url")
    def _clean_trailer_url(self, _key: str, value: Any) -> Optional[str]:
        """Imported packages may name any address; only YouTube videos are kept."""
        return normalize_trailer_url(value)

    @validates("banner_text")
    def _clean_banner_text(self, _key: str, value: Any) -> Optional[str]:
        """Imported packages may hold any text; the ribbon has room for one short line."""
        return normalize_banner_text(value)

    @property
    def scripts(self) -> list[dict[str, Any]]:
        """Returns scripts from original_manifest if present."""
        if not self.original_manifest or not isinstance(self.original_manifest, dict):
            return []
        return list(self.original_manifest.get("scripts", []))

    @scripts.setter
    def scripts(self, value: Optional[list[dict[str, Any]]]) -> None:
        """Sets scripts inside original_manifest and marks original_manifest modified."""
        from sqlalchemy.orm.attributes import flag_modified

        manifest = dict(self.original_manifest or {})
        manifest["scripts"] = list(value or [])
        self.original_manifest = manifest
        flag_modified(self, "original_manifest")

    @property
    def init_script(self) -> Optional[str]:
        """Returns init_script from original_manifest if present."""
        if not self.original_manifest or not isinstance(self.original_manifest, dict):
            return None
        return self.original_manifest.get("init_script")

    @init_script.setter
    def init_script(self, value: Optional[str]) -> None:
        """Sets init_script inside original_manifest and marks original_manifest modified."""
        from sqlalchemy.orm.attributes import flag_modified

        manifest = dict(self.original_manifest or {})
        cleaned = str(value).strip() if value is not None else ""
        manifest["init_script"] = cleaned if cleaned else None
        self.original_manifest = manifest
        flag_modified(self, "original_manifest")

    @property
    def sequence_progression_mode(self) -> str:
        """Returns sequence progression mode: 'linear' or 'dynamic'."""
        if not self.original_manifest or not isinstance(self.original_manifest, dict):
            return "linear"
        mode = self.original_manifest.get(
            "sequence_progression_mode"
        ) or self.original_manifest.get("sequence_progression")
        cleaned = str(mode or "linear").strip().lower()
        return cleaned if cleaned in {"linear", "dynamic"} else "linear"

    @sequence_progression_mode.setter
    def sequence_progression_mode(self, value: Optional[str]) -> None:
        """Sets sequence_progression_mode inside original_manifest and marks original_manifest modified."""
        from sqlalchemy.orm.attributes import flag_modified

        manifest = dict(self.original_manifest or {})
        mode = str(value or "linear").strip().lower()
        manifest["sequence_progression_mode"] = mode if mode in {"dynamic", "linear"} else "linear"
        self.original_manifest = manifest
        flag_modified(self, "original_manifest")

    @property
    def dynamic_generation(self) -> dict[str, Any]:
        """Returns dynamic scene generation settings from original_manifest."""
        from backend.engine.world.dynamic_scene_schemas import normalize_dynamic_generation

        manifest = self.original_manifest if isinstance(self.original_manifest, dict) else {}
        adv_block = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else {}
        raw = manifest.get("dynamic_generation") or adv_block.get("dynamic_generation")
        return normalize_dynamic_generation(raw)

    @dynamic_generation.setter
    def dynamic_generation(self, value: Optional[dict[str, Any]]) -> None:
        """Stores dynamic_generation in original_manifest and mirrors into adventure block."""
        from copy import deepcopy

        from sqlalchemy.orm.attributes import flag_modified

        from backend.engine.world.dynamic_scene_schemas import normalize_dynamic_generation

        manifest = deepcopy(self.original_manifest or {})
        normalized = normalize_dynamic_generation(value)
        manifest["dynamic_generation"] = normalized
        if isinstance(manifest.get("adventure"), dict):
            manifest["adventure"]["dynamic_generation"] = dict(normalized)
        self.original_manifest = manifest
        flag_modified(self, "original_manifest")
