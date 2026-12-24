"""Token estimate of the Pass 1 / Pass 2 prompts for the editor page "Features & token budget".

The estimate measures a real session of the adventure (its latest session of the user), so
the blocks match what a turn sends. A draft of the feature switches is applied to the loaded
adventure in memory only: the measurement runs in a transaction that is rolled back, so
nothing is stored and no files are written.

The CLI ``scripts/prompt_token_budget.py`` uses the same measurement.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import apply_global_settings
from backend.engine.audio.tts_slots import prompt_vocal_direction
from backend.engine.features.settings import normalize_features
from backend.engine.turn.prompt_token_budget import PromptBudgetReport, build_prompt_budget
from backend.engine.turn.silent_protagonist import silent_protagonist_rule
from backend.engine.turn.turn_llm_pipeline import TurnLlmContextBuilder
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.game_session import GameSession
from backend.models.user import User

DEFAULT_USER_MESSAGE = "I look around."
_KEEP_SESSION_SWITCHES: Any = object()


async def latest_user_session(
    db: AsyncSession, adventure: AdventureTemplate, user: User
) -> Optional[GameSession]:
    """The newest session of ``adventure`` that belongs to ``user`` (never another user's)."""
    query = (
        select(GameSession)
        .where(GameSession.template_id == adventure.id, GameSession.user_id == user.id)
        .order_by(GameSession.last_played_at.desc().nulls_last(), GameSession.id.desc())
        .limit(1)
    )
    return (await db.execute(query)).scalars().first()


async def measure_session_budget(
    db: AsyncSession,
    session: GameSession,
    *,
    user_message: str = DEFAULT_USER_MESSAGE,
    language: Optional[str] = None,
    draft_features: Any = _KEEP_SESSION_SWITCHES,
) -> PromptBudgetReport:
    """Loads the session like a turn does and measures its prompt blocks.

    A session plays on its own copy of the adventure, taken when it started. ``draft_features``
    replaces the copy's switches for the measurement, which is how a session started now
    would play with the draft; by default the session's own switches are measured.

    The caller owns the transaction: write-free use only, roll back afterwards.
    """
    owner = (await db.execute(select(User).where(User.id == session.user_id))).scalars().first()
    if owner is None:
        raise LookupError(f"Owner of session {session.id} not found.")
    await apply_global_settings(db, owner)
    manager = GameTurnManager(db, session.id, owner)
    if not await manager.initialize():
        raise LookupError(f"Session {session.id} could not be initialized.")
    if draft_features is not _KEEP_SESSION_SWITCHES:
        manager.adventure.features = normalize_features(draft_features)
    ctx = await TurnLlmContextBuilder(manager).build_context(
        user_msg=user_message, language=language
    )
    adventure = manager.adventure
    tts_provider, use_vocal_tags = prompt_vocal_direction(owner.tts_settings or {})
    return build_prompt_budget(
        ctx,
        adventure=adventure,
        state=manager.state,
        rule_enforcement_mode=adventure.rule_enforcement_mode,
        user_msg=user_message,
        quests=manager._build_mechanics_quests(),
        mechanics_awards=ctx.mechanics_awards,
        narration_style=getattr(manager.state, "narration_style", None),
        narrator_voice=getattr(adventure, "narrator_voice", None),
        tts_provider=tts_provider,
        use_vocal_tags=use_vocal_tags,
        is_chat_mode=not adventure.strict_rules and not adventure.is_adventure_generator,
        silent_protagonist_rule_text=silent_protagonist_rule(manager.state),
        avatar=manager.avatar,
        session_id=session.id,
        adventure_title=session.adventure_title,
    )


async def estimate_adventure_budget(
    db: AsyncSession,
    adventure: AdventureTemplate,
    user: User,
    draft_features: Any,
) -> dict[str, Any]:
    """Pass 1 / Pass 2 token estimate of ``adventure`` with the draft switches applied.

    The draft is what a session started now would play with; saved switches reach only
    sessions started after saving. Without a session of the user for this adventure there is nothing to measure, so the
    answer says so instead of guessing.
    """
    session = await latest_user_session(db, adventure, user)
    if session is None:
        return {"available": False, "reason": "no_session"}
    previous_commit = db.commit
    db.commit = db.flush  # type: ignore[method-assign]
    try:
        report = await measure_session_budget(db, session, draft_features=draft_features)
    finally:
        db.commit = previous_commit  # type: ignore[method-assign]
        await db.rollback()
    return {"available": True, **_summary(report.to_dict())}


def _summary(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": data["session_id"],
        "method": data["method"],
        "pass_totals": data["pass_totals"],
        "blocks": [
            {"key": b["key"], "label": b["label"], "pass": b["pass"], "tokens": b["tokens"]}
            for b in data["blocks"]
        ],
    }
