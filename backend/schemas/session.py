from typing import Any, Optional

from pydantic import BaseModel, field_validator

from backend.core.narration_styles import NarrationStyle
from backend.core.ui_theme import UI_SKIN_AUTO, UI_SKINS


class SessionStateBase(BaseModel):
    current_scene_id: str
    in_game_time: int = 0
    max_memory_turns: int = 10
    enable_history_compression: bool = True
    silent_protagonist: bool = False
    inventory: list[str] = []
    entity_states: dict[str, Any] = {}
    exit_states: dict[str, Any] = {}
    discovered_scenes: list[str] = []
    is_completed: bool = False
    is_debug_enabled: bool = False
    active_sequence_id: Optional[str] = None
    active_sequence_order: int = 1


class SessionStateCreate(SessionStateBase):
    session_id: str


class SessionStateUpdate(BaseModel):
    scene_id: Optional[str] = None
    current_scene_id: Optional[str] = None
    in_game_time: Optional[int] = None
    max_memory_turns: Optional[int] = None
    enable_history_compression: Optional[bool] = None
    silent_protagonist: Optional[bool] = None
    inventory: Optional[list[str]] = None
    entity_states: Optional[dict[str, Any]] = None
    exit_states: Optional[dict[str, Any]] = None
    discovered_scenes: Optional[list[str]] = None
    is_completed: Optional[bool] = None
    is_debug_enabled: Optional[bool] = None
    active_sequence_id: Optional[str] = None
    active_sequence_order: Optional[int] = None


class GameSessionBase(BaseModel):
    user_id: str
    avatar_id: str
    template_id: str
    status: str = "active"
    status_note: Optional[str] = None


class GameSessionCreate(GameSessionBase):
    pass


class GameSessionUpdate(BaseModel):
    status: Optional[str] = None
    status_note: Optional[str] = None
    max_memory_turns: Optional[int] = None
    enable_history_compression: Optional[bool] = None
    narration_style: Optional[NarrationStyle] = None
    # "auto" clears the choice so the adventure's own skin applies again
    ui_skin: Optional[str] = None
    # Auto-Speak flags of this session (enabled, gm, protagonist, npcs, system, readables)
    tts_auto_speak: Optional[dict[str, Any]] = None
    # The player's speech setup per slot (narration / dialogue) chosen in the Sound tab
    tts_slots: Optional[dict[str, Any]] = None
    # Player switch for NPC chatter (conversations the NPCs start by themselves)
    npc_chatter: Optional[bool] = None
    # Player switch: the narrator never voices the protagonist on its own
    silent_protagonist: Optional[bool] = None

    @field_validator("ui_skin")
    @classmethod
    def validate_ui_skin(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == UI_SKIN_AUTO or v in UI_SKINS:
            return v
        raise ValueError(f"Unknown dialog skin: {v}")


class GameSession(GameSessionBase):
    id: str
    state: Optional[SessionStateBase] = None
    model_config = {"from_attributes": True}
