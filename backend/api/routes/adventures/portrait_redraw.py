"""Portrait redraw of a library hero at session start (spec section 5.5).

The session starts with the character's own portrait; one background image generation draws it
again in the adventure's image style from the sheet's appearance. The new file goes into the
session's ``visuals/protagonist`` folder and replaces the portrait of the session avatar only
(``Avatar.profile_image`` and the session's asset snapshot); the library character keeps its
own. Failures keep the original portrait and are only logged.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

import backend.core.database as core_database
from backend.api.routes.adventures.script_image import _style_instruction
from backend.core.config import settings
from backend.core.global_settings import apply_global_settings
from backend.engine.media.image_prompt_context import build_protagonist_image_prompt
from backend.engine.media.media_engine import MediaEngine
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.utils.path_security import safe_data_path, sanitize_path_component

logger = logging.getLogger(__name__)

_ASSET_SNAPSHOT_KEY = "__asset_snapshot__"
# Running redraws, kept so the event loop does not drop the tasks.
_TASKS: set[asyncio.Task] = set()


def _target_dir(session_id: str) -> str:
    return safe_data_path(
        "adventures", "sessions", sanitize_path_component(session_id), "visuals", "protagonist"
    )


async def _draw(
    user: User, adventure: AdventureTemplate, avatar: Avatar, session_id: str
) -> Optional[str]:
    prompt = build_protagonist_image_prompt(
        avatar.name,
        avatar.role,
        avatar.description,
        plot=getattr(adventure, "plot", None),
        appearance=avatar.appearance,
    )
    t2i = dict(user.t2i_settings or {})
    return await asyncio.wait_for(
        MediaEngine.generate_entity_image(
            prompt=prompt,
            adventure_id=adventure.id,
            entity_id=f"hero_{session_id}",
            entity_type="PROTAGONIST",
            user_config={"t2i_settings": t2i, "adventure_title": adventure.title},
            api_keys=user.encrypted_api_keys,
            style_instruction=_style_instruction(user, adventure, apply_style=True),
            use_advanced_model=t2i.get("protagonist_model_quality", "advanced") == "advanced",
            target_dir=_target_dir(session_id),
        ),
        timeout=float(settings.VISUAL_TIMEOUT),
    )


async def _store(db: AsyncSession, session_id: str, avatar: Avatar, url: str) -> None:
    avatar.profile_image = url
    result = await db.execute(select(SessionState).where(SessionState.session_id == session_id))
    state = result.scalars().first()
    if state is not None:
        states = dict(state.entity_states or {})
        snapshot = dict(states.get(_ASSET_SNAPSHOT_KEY) or {})
        snapshot["protagonist"] = url
        states[_ASSET_SNAPSHOT_KEY] = snapshot
        state.entity_states = states
        flag_modified(state, "entity_states")
    await db.commit()


async def redraw_session_portrait(session_id: str, user_id: str) -> Optional[str]:
    """Draws and stores the session hero's portrait; returns its URL, ``None`` on failure."""
    async with core_database.AsyncSessionLocal() as db:
        session = await db.get(GameSession, session_id)
        if not session or session.user_id != user_id:
            return None
        user = await apply_global_settings(db, await db.get(User, user_id))
        adventure = await db.get(AdventureTemplate, session.template_id)
        avatar = await db.get(Avatar, session.avatar_id)
        if not user or not adventure or not avatar:
            return None
        try:
            url = await _draw(user, adventure, avatar, session_id)
        except (TimeoutError, ValueError, OSError) as exc:
            logger.warning("Hero portrait redraw failed for %s: %s", session_id, exc)
            return None
        if url:
            await _store(db, session_id, avatar, url)
        return url


def _finished(task: asyncio.Task) -> None:
    _TASKS.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        # Provider errors of any kind: the original portrait stays.
        logger.warning("Hero portrait redraw crashed: %s", error)


def schedule_portrait_redraw(session_id: str, user_id: str) -> None:
    """Starts the redraw in the background; the session start does not wait for it."""
    task = asyncio.create_task(redraw_session_portrait(session_id, user_id))
    _TASKS.add(task)
    task.add_done_callback(_finished)
