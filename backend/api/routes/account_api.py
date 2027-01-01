"""Self-service account endpoints: credentials, recovery codes, preferences, session history."""

import logging
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.auth_api import UserResponse
from backend.core.account_recovery import issue_recovery_codes, set_new_password
from backend.core.auth import (
    averify_password,
    create_user_access_token,
    get_current_user,
    has_local_password,
    validate_password_strength,
    validate_username,
)
from backend.core.content_credits import CONTENT_CREDITS_KEY, ContentCredits
from backend.core.database import get_db
from backend.core.global_settings import personal_game_settings
from backend.core.tts_preferences import (
    CLOCK_FORMAT_KEY,
    DEFAULT_TTS_PREFERENCES,
    MUSIC_ENABLED_KEY,
    TTS_PREFERENCES_KEY,
)
from backend.crud.crud_player_sessions import (
    MAX_PAGE_SIZE,
    PlayerSessionPage,
    SessionListQuery,
    SessionSort,
    list_player_sessions,
)
from backend.crud.crud_profile import build_user_profile_data
from backend.models.user import User

router = APIRouter(prefix="/users/me", tags=["Account"])
logger = logging.getLogger(__name__)

USER_DEP = Depends(get_current_user)
DB_DEP = Depends(get_db)


class UserCredentialsUpdateRequest(BaseModel):
    current_password: str
    username: Optional[str] = None
    password: Optional[str] = None
    # Keeps a remembered sign-in remembered when the new token replaces the old one.
    remember_me: bool = False


class UserCredentialsUpdateResponse(BaseModel):
    user: UserResponse
    access_token: Optional[str] = None
    token_type: Optional[str] = None


class CurrentPasswordRequest(BaseModel):
    current_password: str


class RecoveryCodesResponse(BaseModel):
    codes: list[str]


class PreferencesUpdateRequest(BaseModel):
    default_language: Optional[str] = Field(default=None, max_length=20)
    tts_preferences: Optional[dict[str, Any]] = None
    clock_format: Optional[Literal["adventure", "24h", "12h"]] = None
    music_enabled: Optional[bool] = None
    content_credits: Optional[ContentCredits] = None


def _clean_tts_preferences(raw: dict[str, Any]) -> dict[str, bool]:
    """Keep only known Auto-Speak flags; missing flags fall back to their defaults."""
    return {key: bool(raw.get(key, default)) for key, default in DEFAULT_TTS_PREFERENCES.items()}


async def _require_current_password(user: User, current_password: str) -> None:
    if not has_local_password(user):
        raise HTTPException(
            status_code=400, detail="This account uses external login and has no local password."
        )
    if not await averify_password(current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect current password.")


async def _apply_username_change(db: AsyncSession, user: User, requested: str) -> bool:
    """Validate and apply a new username. Returns True when it actually changed."""
    try:
        new_username = validate_username(requested)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if new_username == user.username:
        return False
    taken = await db.execute(select(User.id).where(User.username == new_username))
    if taken.first() is not None:
        raise HTTPException(status_code=400, detail="This username is already taken.")
    user.username = new_username
    return True


async def _apply_password_change(user: User, current_password: str, new_password: str) -> None:
    if new_password == current_password:
        raise HTTPException(
            status_code=400, detail="The new password must differ from the current one."
        )
    try:
        validate_password_strength(new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Revokes every other session; the caller receives a fresh token below.
    await set_new_password(user, new_password)


@router.put("/credentials", response_model=UserCredentialsUpdateResponse)
async def update_my_credentials(
    request: UserCredentialsUpdateRequest,
    current_user: User = USER_DEP,
    db: AsyncSession = DB_DEP,
):
    """
    Update the user's own username and/or password.
    Requires the current password to verify identity.
    """
    await _require_current_password(current_user, request.current_password)
    if request.username is None and request.password is None:
        raise HTTPException(
            status_code=400, detail="You must provide a new username or a new password."
        )

    changed = False
    if request.username is not None:
        changed = await _apply_username_change(db, current_user, request.username)
    if request.password is not None:
        await _apply_password_change(current_user, request.current_password, request.password)
        changed = True

    await db.commit()
    await db.refresh(current_user)

    access_token = (
        create_user_access_token(current_user, remember=request.remember_me) if changed else None
    )
    return UserCredentialsUpdateResponse(
        user=UserResponse(**await build_user_profile_data(db, current_user)),
        access_token=access_token,
        token_type="bearer" if access_token else None,
    )


@router.post("/recovery-codes", response_model=RecoveryCodesResponse)
async def regenerate_my_recovery_codes(
    request: CurrentPasswordRequest,
    current_user: User = USER_DEP,
    db: AsyncSession = DB_DEP,
):
    """Create a fresh set of one-time recovery codes (invalidates the previous set)."""
    await _require_current_password(current_user, request.current_password)
    codes = issue_recovery_codes(current_user)
    await db.commit()
    logger.info("Issued new recovery codes for user %s", current_user.id)
    return RecoveryCodesResponse(codes=codes)


@router.put("/preferences", response_model=UserResponse)
async def update_my_preferences(
    request: PreferencesUpdateRequest,
    current_user: User = USER_DEP,
    db: AsyncSession = DB_DEP,
):
    """Players may update their own preferences (the generic user update is admin-only).

    Only the fields present in the request change, so each profile section saves on its own.
    """
    if "default_language" in request.model_fields_set:
        current_user.default_language = (request.default_language or "").strip() or None
    if request.tts_preferences is not None:
        current_user.game_settings = {
            **personal_game_settings(current_user.game_settings),
            TTS_PREFERENCES_KEY: _clean_tts_preferences(request.tts_preferences),
        }
        flag_modified(current_user, "game_settings")
    if request.clock_format is not None:
        current_user.game_settings = {
            **personal_game_settings(current_user.game_settings),
            CLOCK_FORMAT_KEY: request.clock_format,
        }
        flag_modified(current_user, "game_settings")
    if request.music_enabled is not None:
        current_user.game_settings = {
            **personal_game_settings(current_user.game_settings),
            MUSIC_ENABLED_KEY: request.music_enabled,
        }
        flag_modified(current_user, "game_settings")
    if request.content_credits is not None:
        current_user.game_settings = {
            **personal_game_settings(current_user.game_settings),
            CONTENT_CREDITS_KEY: request.content_credits.model_dump(),
        }
        flag_modified(current_user, "game_settings")
    await db.commit()
    await db.refresh(current_user)
    return await build_user_profile_data(db, current_user)


@router.get("/sessions", response_model=PlayerSessionPage)
async def list_my_sessions(
    status: Optional[str] = Query(default=None, pattern="^(active|completed|game_over|archived)$"),
    search: str = Query(default="", max_length=100),
    sort: SessionSort = "recent",
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    current_user: User = USER_DEP,
    db: AsyncSession = DB_DEP,
):
    """One page of the profile's adventure history, with per-status counts for the filters."""
    params = SessionListQuery(status=status, search=search, sort=sort, limit=limit, offset=offset)
    return await list_player_sessions(db, current_user, params)
