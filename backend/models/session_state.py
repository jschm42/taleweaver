import sqlalchemy as sa
import uuid6
from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship, synonym

from backend.models.base import Base, TimestampMixin


class SessionState(Base, TimestampMixin):
    __tablename__ = "session_states"
    __table_args__ = (
        Index("ix_session_states_session_id", "session_id"),
        Index("ix_session_states_template_id", "template_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid6.uuid7()))
    session_id = Column(String(36), ForeignKey("game_sessions.id"), nullable=False)

    # Denormalized fields for easier querying
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    template_id = Column(
        String(36), ForeignKey("adventure_templates.id", ondelete="SET NULL"), nullable=True
    )
    avatar_id = Column(String(36), ForeignKey("avatars.id"), nullable=True)

    # Current Runtime State
    current_scene_id = Column(String(100), nullable=False, default="START")
    in_game_time = Column(Integer, default=0, nullable=False)
    max_memory_turns = Column(Integer, default=10, nullable=False)
    time_system = Column(String(20), default="calendar", nullable=False)
    time_config = Column(JSON, nullable=True)
    inventory = Column(JSON, nullable=True, default=[])

    # Progress trackers
    entity_states = Column(JSON, nullable=True, default={})
    exit_states = Column(JSON, nullable=True, default={})
    discovered_scenes = Column(JSON, nullable=True, default=[])
    quests = Column(JSON, nullable=True, default=[])
    world_memories = Column(JSON, nullable=True, default=[])
    world_rumors = Column(JSON, nullable=True, default=[])
    compressed_history = Column(JSON, nullable=True, default=None)
    enable_history_compression = Column(Boolean, default=True, nullable=False)
    # How much the narrator writes per turn (terse | dialogue | balanced | rich | epic), see core/narration_styles.py
    narration_style = Column(
        String(16), default="balanced", nullable=False, server_default="balanced"
    )
    # Dialog skin the player picked for this session; NULL means "auto" (see core/ui_theme.py)
    ui_skin = Column(String(16), nullable=True)
    # Player option: the narrator never voices the protagonist unless the player wrote the speech
    silent_protagonist = Column(Boolean, default=False, nullable=False, server_default=sa.text("0"))
    start_datetime = Column(String(36), nullable=True)

    # Session-specific overrides/copies from template
    plot = Column(String(5000), nullable=True)
    rules = Column(String(5000), nullable=True)
    completed_condition = Column(String(1000), nullable=True)
    gameover_condition = Column(String(1000), nullable=True)
    completed_guard_expression = Column(String(2000), nullable=True)
    gameover_guard_expression = Column(String(2000), nullable=True)

    # Active Sequence Tracking
    active_sequence_id = Column(String(100), nullable=True)
    active_sequence_order = Column(Integer, default=1, nullable=False)
    tts_director_notes = Column(String(5000), nullable=True)
    selected_image_styles = Column(JSON, nullable=True)
    selected_tone = Column(JSON, nullable=True)

    # Runtime flags
    is_completed = Column(Boolean, default=False)
    is_debug_enabled = Column(Boolean, default=False)
    is_walkthrough_revealed = Column(Boolean, default=False)
    allow_dynamic_items = Column(Boolean, default=False, nullable=False)

    # Relationships
    session = relationship("GameSession", back_populates="state")

    # Legacy aliases for backward compatibility during migration rollout.
    adventure_id = synonym("template_id")
    scene_id = synonym("current_scene_id")
    elapsed_ticks = synonym("in_game_time")
