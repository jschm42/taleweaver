"""Hints from Buzz: ``GET /{game_id}/hint`` (offer) and ``POST /{game_id}/hint`` (buy one)."""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.rules.hints import HintLevel
from backend.engine.turn.buzz_hint import (
    HintGenerationError,
    HintUnavailableError,
    buy_hint,
    hint_offer,
)
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Gameplay"])


class HintRequest(BaseModel):
    level: HintLevel
    # Bable Fish language; without it Buzz answers in the language of the story.
    language: Optional[str] = Field(default=None, max_length=50)


async def _load_game(game_id: str, db: AsyncSession, user: User) -> GameTurnManager:
    manager = GameTurnManager(db, game_id, user)
    if not await manager.initialize():
        raise HTTPException(status_code=404, detail="Session not found.")
    return manager


@router.get("/{game_id}/hint")
async def get_hint_offer(
    game_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Prices, the player's XP and the last hint of the current chapter (free to hear again)."""
    manager = await _load_game(game_id, db, current_user)
    return hint_offer(manager.adventure, manager.state, manager.avatar.exp or 0)


@router.post("/{game_id}/hint")
async def post_hint(
    game_id: str,
    payload: HintRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Generates a hint for the current chapter and charges its XP."""
    manager = await _load_game(game_id, db, current_user)
    session = manager.state.session
    if session is not None and session.status in {"completed", "game_over"}:
        raise HTTPException(status_code=409, detail="This adventure has ended.")
    try:
        return await buy_hint(manager, payload.level, (payload.language or "").strip() or None)
    except HintUnavailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except HintGenerationError:
        logger.exception("Hint generation failed for session %s", manager.state.session_id)
        raise HTTPException(
            status_code=502, detail="Buzz could not think of a hint. No XP was charged."
        ) from None
