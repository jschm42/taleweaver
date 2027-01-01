"""API routes for Character Chat (Phase C, docs/specs/character_chat.md)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.llm_router import GameMasterLLM
from backend.core.turn_key_preflight import ensure_turn_providers_available
from backend.core.ui_theme import UI_SKINS
from backend.engine.character_chat.locks import release_chat_lock, try_acquire_chat_lock
from backend.engine.character_chat.members import (
    DEFAULT_UI_SKIN,
    MAX_CHAT_MEMBERS,
    MIN_CHAT_MEMBERS,
    default_chat_title,
)
from backend.engine.character_chat.prompt import build_chat_messages
from backend.engine.character_chat.service import (
    build_members_for_ids,
    delete_trailing_character_replies,
    fetch_paged_messages,
    fetch_recent_history,
    format_chat_markdown,
    load_max_age_rating,
    load_user_characters_map,
    maybe_update_summary,
    refresh_chat_members,
    resolve_player_speaker,
    serialize_chat,
    serialize_message,
)
from backend.engine.character_chat.splitter import ReplyStreamSplitter
from backend.models.character_chat import CharacterChat, CharacterChatMessage
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/character-chats", tags=["Character Chats"])

_CLIENT_ERROR_DETAIL = "Failed to generate character reply. Please try again."
_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")


class CreateChatRequest(BaseModel):
    character_ids: list[str]
    ui_skin: Optional[str] = None
    situation: str = Field(default="", max_length=500)
    title: Optional[str] = Field(default=None, max_length=200)
    player_character_id: Optional[str] = None


class UpdateChatRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    situation: Optional[str] = Field(default=None, max_length=500)
    ui_skin: Optional[str] = None
    character_ids: Optional[list[str]] = None
    player_character_id: Optional[str] = None


class SendMessageRequest(BaseModel):
    content: Optional[str] = Field(default=None, max_length=4000)
    continue_group: bool = False


def _validate_skin(raw: Optional[str]) -> str:
    if raw is None:
        return DEFAULT_UI_SKIN
    skin = raw.strip().lower()
    if skin not in UI_SKINS:
        raise HTTPException(status_code=400, detail=f"Invalid dialog skin: {raw!r}.")
    return skin


async def _owned_chat(db: AsyncSession, chat_id: str, user: User) -> CharacterChat:
    result = await db.execute(
        select(CharacterChat).where(
            CharacterChat.id == chat_id,
            CharacterChat.user_id == user.id,
        )
    )
    chat = result.scalars().first()
    if chat is None:
        raise HTTPException(status_code=404, detail="Character chat not found.")
    return chat


async def _validated_members(
    db: AsyncSession,
    user: User,
    character_ids: list[str],
) -> list[dict[str, Any]]:
    if not (MIN_CHAT_MEMBERS <= len(character_ids) <= MAX_CHAT_MEMBERS):
        raise HTTPException(
            status_code=400,
            detail=f"Pick between {MIN_CHAT_MEMBERS} and {MAX_CHAT_MEMBERS} characters.",
        )
    if len(set(character_ids)) != len(character_ids):
        raise HTTPException(status_code=400, detail="Duplicate characters are not allowed.")
    live_map = await load_user_characters_map(db, user.id, character_ids)
    if len(live_map) != len(character_ids):
        raise HTTPException(status_code=404, detail="One or more characters were not found.")
    return build_members_for_ids(character_ids, live_map)


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def _complex_model(user: User) -> tuple[str, str]:
    llm_settings = getattr(user, "llm_settings", None) or {}
    provider = str(
        llm_settings.get("complex_model_provider")
        or llm_settings.get("preferred_provider")
        or "openai"
    ).lower()
    model = str(llm_settings.get("complex_model") or "").strip()
    if not model:
        raise HTTPException(status_code=400, detail="No complex model configured.")
    return provider, model


@router.get("")
async def list_chats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    result = await db.execute(
        select(CharacterChat)
        .where(CharacterChat.user_id == current_user.id)
        .order_by(CharacterChat.last_activity_at.desc(), CharacterChat.id.desc())
    )
    chats = list(result.scalars())
    all_ids = [str(m.get("character_id") or "") for c in chats for m in (c.members or [])]
    live_map = await load_user_characters_map(db, current_user.id, all_ids)
    from backend.engine.character_chat.members import resolve_live_members

    return [
        serialize_chat(chat, resolve_live_members(list(chat.members or []), live_map))
        for chat in chats
    ]


@router.post("", status_code=201)
async def create_chat(
    payload: CreateChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    members = await _validated_members(db, current_user, payload.character_ids)
    skin = _validate_skin(payload.ui_skin)
    player_char_id: Optional[str] = None
    if payload.player_character_id:
        owned = await load_user_characters_map(db, current_user.id, [payload.player_character_id])
        if payload.player_character_id not in owned:
            raise HTTPException(status_code=404, detail="Player character not found.")
        player_char_id = payload.player_character_id

    title = (payload.title or "").strip() or default_chat_title(members)
    chat = CharacterChat(
        user_id=current_user.id,
        title=title[:200],
        situation=payload.situation.strip(),
        ui_skin=skin,
        members=members,
        player_character_id=player_char_id,
        last_activity_at=datetime.now(UTC),
    )
    db.add(chat)
    await db.commit()
    await db.refresh(chat)
    return serialize_chat(chat, members)


@router.get("/{chat_id}")
async def get_chat(
    chat_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    before: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    chat = await _owned_chat(db, chat_id, current_user)
    members = await refresh_chat_members(db, chat)
    messages, has_more = await fetch_paged_messages(db, chat.id, limit=limit, before_id=before)
    return {
        "chat": serialize_chat(chat, members),
        "messages": messages,
        "has_more": has_more,
    }


@router.patch("/{chat_id}")
async def update_chat(
    chat_id: str,
    payload: UpdateChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    chat = await _owned_chat(db, chat_id, current_user)
    fields = payload.model_fields_set

    if "title" in fields and payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Title cannot be empty.")
        chat.title = cleaned[:200]
    if "situation" in fields and payload.situation is not None:
        chat.situation = payload.situation.strip()
    if "ui_skin" in fields and payload.ui_skin is not None:
        chat.ui_skin = _validate_skin(payload.ui_skin)
    if "character_ids" in fields and payload.character_ids is not None:
        chat.members = await _validated_members(db, current_user, payload.character_ids)
    if "player_character_id" in fields:
        if payload.player_character_id:
            owned = await load_user_characters_map(
                db, current_user.id, [payload.player_character_id]
            )
            if payload.player_character_id not in owned:
                raise HTTPException(status_code=404, detail="Player character not found.")
            chat.player_character_id = payload.player_character_id
        else:
            chat.player_character_id = None

    await db.commit()
    await db.refresh(chat)
    members = await refresh_chat_members(db, chat)
    return serialize_chat(chat, members)


@router.delete("/{chat_id}", status_code=204)
async def delete_chat(
    chat_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    chat = await _owned_chat(db, chat_id, current_user)
    await db.delete(chat)
    await db.commit()
    return Response(status_code=204)


@router.get("/{chat_id}/export")
async def export_chat(
    chat_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    chat = await _owned_chat(db, chat_id, current_user)
    members = await refresh_chat_members(db, chat)
    rows = list(
        (
            await db.execute(
                select(CharacterChatMessage)
                .where(CharacterChatMessage.chat_id == chat.id)
                .order_by(CharacterChatMessage.created_at.asc(), CharacterChatMessage.id.asc())
            )
        ).scalars()
    )
    markdown = format_chat_markdown(chat, members, rows)
    safe_name = _FILENAME_UNSAFE.sub("-", chat.title.lower()).strip("-") or "character-chat"
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.md"'},
    )


def _sse_split_event(ev: Any) -> str | None:
    if ev.kind == "start":
        return _sse(
            "reply_start",
            {
                "turn_index": ev.turn_index,
                "speaker_id": ev.member["character_id"],
                "speaker_name": ev.member["name"],
            },
        )
    if ev.kind == "delta":
        return _sse("reply_delta", {"turn_index": ev.turn_index, "delta": ev.text})
    if ev.kind == "end":
        return _sse("reply_end", {"turn_index": ev.turn_index})
    return None


async def _save_replies(
    chat_id: str,
    parsed_replies: list[Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> list[dict[str, Any]]:
    saved_messages: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    async with session_factory() as write_db:
        chat_row = await write_db.get(CharacterChat, chat_id)
        for reply in parsed_replies:
            row = CharacterChatMessage(
                chat_id=chat_id,
                sender="character",
                speaker_id=reply.member["character_id"],
                speaker_name=reply.member["name"],
                text=reply.text,
            )
            write_db.add(row)
            await write_db.flush()
            saved_messages.append(serialize_message(row))
        if chat_row is not None:
            chat_row.last_activity_at = now
        await write_db.commit()
    return saved_messages


async def _stream_reply(
    *,
    chat_id: str,
    user: User,
    provider: str,
    model: str,
    members: list[dict[str, Any]],
    prompt_messages: list[dict[str, str]],
    user_message_payload: Optional[dict[str, Any]],
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[str]:
    if user_message_payload is not None:
        yield _sse("user_message", {"message": user_message_payload})

    splitter = ReplyStreamSplitter(members)
    try:
        llm = GameMasterLLM(user=user, provider=provider, model_category="complex")
        raw_stream = llm.stream_simple_task(
            system_prompt="",
            user_prompt="",
            model=model,
            messages=prompt_messages,
            operation="character_chat_reply",
            phase="dialogue",
        )
        async for chunk in raw_stream:
            if not chunk:
                continue
            for ev in splitter.feed(chunk):
                frame = _sse_split_event(ev)
                if frame:
                    yield frame

        tail_events, parsed_replies = splitter.finish()
        for ev in tail_events:
            frame = _sse_split_event(ev)
            if frame:
                yield frame

        if not parsed_replies:
            yield _sse("error", {"detail": _CLIENT_ERROR_DETAIL, "retryable": True})
            return

        saved_messages = await _save_replies(chat_id, parsed_replies, session_factory)
        await maybe_update_summary(chat_id, user, session_factory)
        yield _sse("done", {"messages": saved_messages})
    except Exception:
        logger.exception("Character chat stream failed for chat %s", chat_id)
        yield _sse("error", {"detail": _CLIENT_ERROR_DETAIL, "retryable": True})
    finally:
        await release_chat_lock(chat_id)


@router.post("/{chat_id}/messages")
async def send_message(
    chat_id: str,
    payload: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    chat = await _owned_chat(db, chat_id, current_user)
    ensure_turn_providers_available(current_user)
    provider, model = _complex_model(current_user)
    members = await refresh_chat_members(db, chat)

    cleaned_content = (payload.content or "").strip()
    continue_group = payload.continue_group or not cleaned_content
    if continue_group and len(members) < 2:
        raise HTTPException(
            status_code=400,
            detail="Only group chats can continue without a player message.",
        )

    if not await try_acquire_chat_lock(chat.id):
        raise HTTPException(
            status_code=409,
            detail="A reply is already being generated for this chat.",
        )

    try:
        user_msg_payload: Optional[dict[str, Any]] = None
        speaker_name, player_sheet = await resolve_player_speaker(
            db, current_user.id, chat.player_character_id
        )
        if not continue_group:
            msg = CharacterChatMessage(
                chat_id=chat.id,
                sender="user",
                speaker_id=chat.player_character_id or current_user.id,
                speaker_name=speaker_name,
                text=cleaned_content,
            )
            db.add(msg)
            chat.last_activity_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(msg)
            user_msg_payload = serialize_message(msg)

        history = await fetch_recent_history(db, chat.id)
        max_rating = await load_max_age_rating(db)
        prompt_messages = build_chat_messages(
            members,
            history,
            situation=chat.situation,
            summary=chat.summary,
            max_age_rating=max_rating,
            player_character=player_sheet,
            continue_group=continue_group,
        )
    except Exception:
        await release_chat_lock(chat.id)
        raise

    session_factory = async_sessionmaker(bind=db.bind, class_=AsyncSession, expire_on_commit=False)
    return StreamingResponse(
        _stream_reply(
            chat_id=chat.id,
            user=current_user,
            provider=provider,
            model=model,
            members=members,
            prompt_messages=prompt_messages,
            user_message_payload=user_msg_payload,
            session_factory=session_factory,
        ),
        media_type="text/event-stream",
    )


@router.post("/{chat_id}/retry")
async def retry_last_reply(
    chat_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    chat = await _owned_chat(db, chat_id, current_user)
    ensure_turn_providers_available(current_user)
    provider, model = _complex_model(current_user)
    members = await refresh_chat_members(db, chat)

    if not await try_acquire_chat_lock(chat.id):
        raise HTTPException(
            status_code=409,
            detail="A reply is already being generated for this chat.",
        )

    try:
        has_user_tail = await delete_trailing_character_replies(db, chat.id)
        continue_group = not has_user_tail
        if continue_group and len(members) < 2:
            raise HTTPException(status_code=400, detail="Nothing to retry.")

        _speaker_name, player_sheet = await resolve_player_speaker(
            db, current_user.id, chat.player_character_id
        )
        history = await fetch_recent_history(db, chat.id)
        max_rating = await load_max_age_rating(db)
        prompt_messages = build_chat_messages(
            members,
            history,
            situation=chat.situation,
            summary=chat.summary,
            max_age_rating=max_rating,
            player_character=player_sheet,
            continue_group=continue_group,
        )
    except Exception:
        await release_chat_lock(chat.id)
        raise

    session_factory = async_sessionmaker(bind=db.bind, class_=AsyncSession, expire_on_commit=False)
    return StreamingResponse(
        _stream_reply(
            chat_id=chat.id,
            user=current_user,
            provider=provider,
            model=model,
            members=members,
            prompt_messages=prompt_messages,
            user_message_payload=None,
            session_factory=session_factory,
        ),
        media_type="text/event-stream",
    )
