"""What the turn pipeline parts in ``engine.turn`` need from the turn manager.

``GameTurnManager`` (``backend/api/routes/adventures/gameplay_logic.py``) satisfies this
protocol. Engine code depends on the protocol, never on the manager's module, so the
engine does not import the API layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.engine.scripting.context import GameContext
    from backend.engine.scripting.runner import ScriptChangeset, ScriptRunner
    from backend.models.avatar import Avatar
    from backend.models.session_state import SessionState
    from backend.models.user import User
    from backend.models.world_entity import WorldEntity


class TurnHost(Protocol):
    """The turn manager as seen by the guardrails and the combat manager."""

    db: AsyncSession
    game_id: str
    user: User
    state: SessionState | None
    avatar: Avatar | None
    adventure: Any
    turn_language: str | None
    arrival_narration: bool
    combat: Any
    pending_npc_attacks: list[str]
    _combat_state_helper: Any

    def new_llm(self, provider: str, model_category: str) -> Any:
        """A ``GameMasterLLM`` for this turn's user."""
        ...

    async def _save_chat_message(self, role: str, content: str, raw: bool = False) -> Any: ...

    def _switch_story_flags(self, *args: Any, **kwargs: Any) -> dict[str, bool]: ...

    async def _apply_game_event(self, *args: Any, **kwargs: Any) -> list[str]: ...

    async def _apply_script_changeset(
        self, changeset: ScriptChangeset, game_event: Any = None
    ) -> list[str]: ...

    async def _apply_switch_outcomes(self, *args: Any, **kwargs: Any) -> list[str]: ...

    async def _build_script_context(self) -> GameContext: ...

    def _get_script_runner(self) -> ScriptRunner: ...

    async def _execute_inline_script(
        self,
        code: str,
        trigger_name: str,
        target_id: str,
        extra_scope: dict[str, Any] | None = None,
    ) -> list[str]: ...

    async def _find_scene_npc_by_hint(self, *args: Any, **kwargs: Any) -> WorldEntity | None: ...

    def _is_npc_defeated(self, *args: Any, **kwargs: Any) -> bool: ...

    async def _finalize_session(self, status: str, note: str | None = None) -> Any: ...

    def _can_respawn(self) -> bool:
        """Whether a protagonist at 0 HP would respawn now."""
        ...

    async def _respawn_protagonist(self) -> str | None:
        """Revives the fallen protagonist at the revival point; returns the note."""
        ...

    async def _build_sheet_payload(self) -> dict[str, Any]:
        """``sheet`` and ``entities`` of the client's final stream event."""
        ...

    async def _build_map_payload(self, *args: Any, **kwargs: Any) -> dict[str, Any]: ...

    def _build_prompt_suggestions_payload(self) -> dict[str, Any]: ...

    def _build_terminal_flags_payload(self) -> dict[str, Any]: ...

    async def _generate_prompt_suggestions(self, *args: Any, **kwargs: Any) -> Any: ...

    async def _load_last_assistant_message(self, *args: Any, **kwargs: Any) -> Any: ...
