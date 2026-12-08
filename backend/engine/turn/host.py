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
    """The turn manager as seen by the guardrails."""

    db: AsyncSession
    game_id: str
    user: User
    state: SessionState | None
    avatar: Avatar | None
    adventure: Any
    turn_language: str | None
    arrival_narration: bool
    combat: Any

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
