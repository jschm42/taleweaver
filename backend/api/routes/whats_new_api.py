"""Per-user 'What's New' changelog endpoints backed by ``backend/data/whats_new.json``."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.global_settings import personal_game_settings
from backend.core.tts_preferences import WHATS_NEW_LAST_SEEN_KEY
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/whats-new", tags=["What's New"])

MAX_ENTRIES = 5
_DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "whats_new.json"


class WhatsNewEntry(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=160)
    version: str = Field(default="", max_length=40)
    date: str = Field(default="", max_length=40)
    body: str = Field(default="")


class WhatsNewResponse(BaseModel):
    entries: list[WhatsNewEntry]
    latest_id: Optional[str] = None
    last_seen_id: Optional[str] = None
    has_unread: bool = False


class WhatsNewSeenPayload(BaseModel):
    last_seen_id: Optional[str] = Field(default=None, max_length=100)


class WhatsNewSeenResponse(BaseModel):
    last_seen_id: Optional[str] = None
    has_unread: bool = False


def load_whats_new_entries(path: Path = _DATA_FILE) -> list[WhatsNewEntry]:
    """Read and return up to the latest ``MAX_ENTRIES`` changelog entries."""
    if not path.is_file():
        return []
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read What's New file '%s': %s", path, exc)
        return []
    if not isinstance(raw, list):
        logger.warning("What's New file '%s' must contain a JSON array.", path)
        return []
    entries: list[WhatsNewEntry] = []
    for item in raw:
        if len(entries) >= MAX_ENTRIES:
            break
        try:
            entries.append(WhatsNewEntry.model_validate(item))
        except Exception as exc:
            logger.warning("Skipping invalid What's New entry: %s", exc)
    return entries


def _user_last_seen(user: User) -> Optional[str]:
    val = (user.game_settings or {}).get(WHATS_NEW_LAST_SEEN_KEY)
    return val if isinstance(val, str) and val.strip() else None


@router.get("", response_model=WhatsNewResponse)
async def get_whats_new(current_user: User = Depends(get_current_user)) -> WhatsNewResponse:
    """Return the last 5 What's New entries and the current user's unread status."""
    entries = load_whats_new_entries()
    latest_id = entries[0].id if entries else None
    last_seen_id = _user_last_seen(current_user)
    has_unread = bool(latest_id and latest_id != last_seen_id)
    return WhatsNewResponse(
        entries=entries,
        latest_id=latest_id,
        last_seen_id=last_seen_id,
        has_unread=has_unread,
    )


@router.put("/seen", response_model=WhatsNewSeenResponse)
async def mark_whats_new_seen(
    payload: WhatsNewSeenPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WhatsNewSeenResponse:
    """Persist the latest What's New entry acknowledged by the current user."""
    entries = load_whats_new_entries()
    latest_id = entries[0].id if entries else None
    known_ids = {entry.id for entry in entries}
    requested = (payload.last_seen_id or "").strip() or latest_id
    target_id = requested if requested in known_ids else latest_id
    if not target_id:
        return WhatsNewSeenResponse(last_seen_id=None, has_unread=False)

    personal = personal_game_settings(current_user.game_settings)
    current_user.game_settings = {**personal, WHATS_NEW_LAST_SEEN_KEY: target_id}
    await db.commit()
    return WhatsNewSeenResponse(
        last_seen_id=target_id,
        has_unread=bool(latest_id and latest_id != target_id),
    )
