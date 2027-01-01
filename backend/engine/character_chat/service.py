"""Database and serialization helpers for Character Chat."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.core.content_rating import read_age_rating_policy
from backend.core.global_settings import read_server_settings
from backend.engine.character_chat.members import (
    build_member_snapshot,
    resolve_live_members,
)
from backend.engine.character_chat.prompt import DEFAULT_PLAYER_NAME
from backend.engine.character_chat.summary import (
    KEEP_RECENT_COUNT,
    SUMMARY_THRESHOLD,
    summarize_older_messages,
)
from backend.models.character_chat import CharacterChat, CharacterChatMessage
from backend.models.user_character import UserCharacter


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.isoformat()


def serialize_message(msg: CharacterChatMessage) -> dict[str, Any]:
    """Serialize a CharacterChatMessage row for API responses."""
    return {
        "id": msg.id,
        "chat_id": msg.chat_id,
        "sender": msg.sender,
        "speaker_id": msg.speaker_id,
        "speaker_name": msg.speaker_name,
        "text": msg.text,
        "created_at": _iso(msg.created_at),
    }


def serialize_chat(
    chat: CharacterChat,
    members: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Serialize a CharacterChat row for API responses."""
    return {
        "id": chat.id,
        "title": chat.title,
        "situation": chat.situation,
        "ui_skin": chat.ui_skin,
        "members": members if members is not None else list(chat.members or []),
        "player_character_id": chat.player_character_id,
        "last_activity_at": _iso(chat.last_activity_at),
        "created_at": _iso(chat.created_at),
    }


async def load_user_characters_map(
    db: AsyncSession,
    user_id: str,
    character_ids: list[str],
) -> dict[str, UserCharacter]:
    """Load owned UserCharacter rows keyed by id."""
    clean_ids = [cid for cid in character_ids if cid]
    if not clean_ids:
        return {}
    result = await db.execute(
        select(UserCharacter).where(
            UserCharacter.user_id == user_id,
            UserCharacter.id.in_(clean_ids),
        )
    )
    return {char.id: char for char in result.scalars()}


async def refresh_chat_members(
    db: AsyncSession,
    chat: CharacterChat,
) -> list[dict[str, Any]]:
    """Return live-refreshed member dicts for ``chat`` without mutating the DB row."""
    stored = list(chat.members or [])
    char_ids = [str(m.get("character_id") or "") for m in stored]
    live_map = await load_user_characters_map(db, chat.user_id, char_ids)
    return resolve_live_members(stored, live_map)


def build_members_for_ids(
    character_ids: list[str],
    live_map: dict[str, UserCharacter],
) -> list[dict[str, Any]]:
    """Build ordered member snapshots with keys ``c1``..``c5``."""
    return [
        build_member_snapshot(live_map[cid], f"c{idx + 1}") for idx, cid in enumerate(character_ids)
    ]


async def fetch_paged_messages(
    db: AsyncSession,
    chat_id: str,
    *,
    limit: int = 50,
    before_id: Optional[str] = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Return ``(messages_oldest_first, has_more)`` for a chat."""
    stmt = (
        select(CharacterChatMessage)
        .where(CharacterChatMessage.chat_id == chat_id)
        .order_by(CharacterChatMessage.created_at.desc(), CharacterChatMessage.id.desc())
        .limit(limit + 1)
    )
    if before_id:
        anchor = await db.get(CharacterChatMessage, before_id)
        if anchor is not None and anchor.chat_id == chat_id:
            stmt = stmt.where(
                (CharacterChatMessage.created_at < anchor.created_at)
                | (
                    (CharacterChatMessage.created_at == anchor.created_at)
                    & (CharacterChatMessage.id < anchor.id)
                )
            )
    rows = list((await db.execute(stmt)).scalars())
    has_more = len(rows) > limit
    page = list(reversed(rows[:limit]))
    return [serialize_message(m) for m in page], has_more


async def fetch_recent_history(
    db: AsyncSession,
    chat_id: str,
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Return the latest ``limit`` messages in chronological order."""
    stmt = (
        select(CharacterChatMessage)
        .where(CharacterChatMessage.chat_id == chat_id)
        .order_by(CharacterChatMessage.created_at.desc(), CharacterChatMessage.id.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars())
    return [serialize_message(m) for m in reversed(rows)]


async def load_max_age_rating(db: AsyncSession) -> int:
    """Read the server's maximum age rating policy."""
    server = await read_server_settings(db)
    max_rating, _allow_unrated = read_age_rating_policy(server.library_settings)
    return max_rating


async def resolve_player_speaker(
    db: AsyncSession,
    user_id: str,
    player_character_id: Optional[str],
) -> tuple[str, Optional[dict[str, Any]]]:
    """Return ``(speaker_name, optional_sheet)`` for the user's messages."""
    if not player_character_id:
        return DEFAULT_PLAYER_NAME, None
    char_map = await load_user_characters_map(db, user_id, [player_character_id])
    char = char_map.get(player_character_id)
    if char is None:
        return DEFAULT_PLAYER_NAME, None
    sheet = dict(char.sheet or {})
    name = str(sheet.get("name") or DEFAULT_PLAYER_NAME).strip() or DEFAULT_PLAYER_NAME
    return name, sheet


async def delete_trailing_character_replies(db: AsyncSession, chat_id: str) -> bool:
    """Delete the latest turn's character replies before retrying.

    Returns ``True`` if the remaining last message is a user message (so retry should
    not run in group-continue mode), or ``False`` if no user message remains at the end.
    """
    rows = list(
        (
            await db.execute(
                select(CharacterChatMessage)
                .where(CharacterChatMessage.chat_id == chat_id)
                .order_by(CharacterChatMessage.created_at.desc(), CharacterChatMessage.id.desc())
            )
        ).scalars()
    )
    to_delete: list[str] = []
    has_trailing_user = False
    for row in rows:
        if row.sender == "user":
            has_trailing_user = True
            break
        to_delete.append(row.id)

    if to_delete:
        await db.execute(delete(CharacterChatMessage).where(CharacterChatMessage.id.in_(to_delete)))
        await db.commit()
    return has_trailing_user


async def maybe_update_summary(
    chat_id: str,
    user: Any,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Fold older unsummarized messages into ``chat.summary`` in a short transaction."""
    async with session_factory() as db:
        chat = await db.get(CharacterChat, chat_id)
        if chat is None:
            return
        stmt = (
            select(CharacterChatMessage)
            .where(CharacterChatMessage.chat_id == chat_id)
            .order_by(CharacterChatMessage.created_at.asc(), CharacterChatMessage.id.asc())
        )
        all_rows = list((await db.execute(stmt)).scalars())
        start_idx = 0
        if chat.summary_until_message_id:
            for idx, row in enumerate(all_rows):
                if row.id == chat.summary_until_message_id:
                    start_idx = idx + 1
                    break
        unsummarized = all_rows[start_idx:]
        if len(unsummarized) < SUMMARY_THRESHOLD:
            return
        cutoff = len(unsummarized) - KEEP_RECENT_COUNT
        if cutoff <= 0:
            return
        to_fold = unsummarized[:cutoff]
        previous_summary = chat.summary or ""
        serialized = [serialize_message(m) for m in to_fold]

    new_summary = await summarize_older_messages(user, previous_summary, serialized)
    if not new_summary:
        return

    async with session_factory() as db:
        chat = await db.get(CharacterChat, chat_id)
        if chat is None:
            return
        chat.summary = new_summary
        chat.summary_until_message_id = to_fold[-1].id
        await db.commit()


def format_chat_markdown(
    chat: CharacterChat,
    members: list[dict[str, Any]],
    messages: list[CharacterChatMessage],
) -> str:
    """Render a character chat as a readable Markdown transcript."""
    cast_names = ", ".join(str(m.get("name") or "") for m in members if m.get("name"))
    lines = [f"# {chat.title}", ""]
    if cast_names:
        lines.append(f"**Cast:** {cast_names}")
    if chat.situation:
        lines.append(f"**Situation:** {chat.situation}")
    lines.extend(["", "---", ""])
    for msg in messages:
        lines.append(f"**{msg.speaker_name}:** {msg.text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
