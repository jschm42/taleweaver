"""Tests for Character Chat (Phase C, C1/C3 backend)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.core.llm_router import GameMasterLLM
from backend.engine.character_chat.locks import release_chat_lock, try_acquire_chat_lock
from backend.engine.character_chat.prompt import build_chat_system_prompt
from backend.engine.character_chat.splitter import ReplyStreamSplitter
from backend.models.character_chat import CharacterChatMessage
from backend.models.user import User
from backend.models.user_character import UserCharacter
from tests.conftest import TestSessionLocal, seed_server_settings


def _headers(username: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _seed_user_with_chars(username: str, count: int) -> tuple[str, list[str]]:
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            llm_settings={
                "preferred_provider": "ollama",
                "complex_model_provider": "ollama",
                "complex_model": "llama3",
                "small_model_provider": "ollama",
                "small_model": "llama3",
                "ollama_url": "http://localhost:11434",
            },
        )
        user = User(
            username=username,
            hashed_password="x",
            role="user",
        )
        db.add(user)
        await db.flush()
        char_ids: list[str] = []
        for idx in range(count):
            char = UserCharacter(
                user_id=user.id,
                sheet={
                    "name": f"Hero {idx + 1}",
                    "role": "Scout",
                    "personality": "Curious and brave",
                    "profile_image": f"/data/characters/{idx}.png",
                    "voice": "Kore",
                    "strength": 18,
                    "hp": 40,
                },
            )
            db.add(char)
            await db.flush()
            char_ids.append(char.id)
        await db.commit()
        return user.id, char_ids


def test_splitter_splits_markers_and_partial_chunks():
    members = [
        {"key": "c1", "character_id": "id1", "name": "Aria"},
        {"key": "c2", "character_id": "id2", "name": "Bram"},
    ]
    splitter = ReplyStreamSplitter(members)

    events = []
    for chunk in ["@c", "1: Hello ", "there!\n@c2", ": Well met."]:
        events.extend(splitter.feed(chunk))
    tail_events, replies = splitter.finish()
    events.extend(tail_events)

    assert len(replies) == 2
    assert replies[0].member["name"] == "Aria"
    assert replies[0].text == "Hello there!"
    assert replies[1].member["name"] == "Bram"
    assert replies[1].text == "Well met."
    assert [e.kind for e in events if e.kind == "start"] == ["start", "start"]


def test_splitter_defaults_unmarked_text_to_first_character():
    members = [{"key": "c1", "character_id": "id1", "name": "Aria"}]
    splitter = ReplyStreamSplitter(members)
    splitter.feed("Just talking directly.")
    _, replies = splitter.finish()

    assert len(replies) == 1
    assert replies[0].member["character_id"] == "id1"
    assert replies[0].text == "Just talking directly."


def test_system_prompt_uses_gamer_and_hides_stats():
    members = [
        {
            "key": "c1",
            "character_id": "id1",
            "name": "Aria",
            "persona": "Name: Aria\nRole: Scout\nPersonality: Curious",
        }
    ]
    prompt = build_chat_system_prompt(members, situation="By the campfire", max_age_rating=12)

    assert '"Gamer"' in prompt
    assert "By the campfire" in prompt
    assert "Aria" in prompt
    assert "strength" not in prompt.lower()


@pytest.mark.asyncio
async def test_create_chat_validation_bounds_duplicates_and_foreign(client, setup_test_db):
    _, own_ids = await _seed_user_with_chars("alice", 6)
    _, other_ids = await _seed_user_with_chars("bob", 1)

    empty = await client.post(
        "/api/character-chats", json={"character_ids": []}, headers=_headers("alice")
    )
    too_many = await client.post(
        "/api/character-chats", json={"character_ids": own_ids}, headers=_headers("alice")
    )
    dup = await client.post(
        "/api/character-chats",
        json={"character_ids": [own_ids[0], own_ids[0]]},
        headers=_headers("alice"),
    )
    foreign = await client.post(
        "/api/character-chats", json={"character_ids": [other_ids[0]]}, headers=_headers("alice")
    )
    bad_skin = await client.post(
        "/api/character-chats",
        json={"character_ids": [own_ids[0]], "ui_skin": "auto"},
        headers=_headers("alice"),
    )

    assert empty.status_code == 400
    assert too_many.status_code == 400
    assert dup.status_code == 400
    assert foreign.status_code == 404
    assert bad_skin.status_code == 400


@pytest.mark.asyncio
async def test_chat_lifecycle_live_edit_and_deleted_character(client, setup_test_db):
    _, ids = await _seed_user_with_chars("charlie", 2)

    created = await client.post(
        "/api/character-chats",
        json={"character_ids": ids, "ui_skin": "noir", "situation": "Rainy tavern"},
        headers=_headers("charlie"),
    )
    assert created.status_code == 201
    chat_id = created.json()["id"]
    assert created.json()["title"] == "Hero 1 & Hero 2"

    # Edit Hero 1 and delete Hero 2 in library
    await client.put(
        f"/api/characters/{ids[0]}",
        json={"sheet": {"name": "Aria Renamed", "role": "Captain"}},
        headers=_headers("charlie"),
    )
    await client.delete(f"/api/characters/{ids[1]}", headers=_headers("charlie"))

    opened = await client.get(f"/api/character-chats/{chat_id}", headers=_headers("charlie"))
    assert opened.status_code == 200
    members = opened.json()["chat"]["members"]
    assert members[0]["name"] == "Aria Renamed"
    assert members[0]["deleted"] is False
    assert members[1]["name"] == "Hero 2"
    assert members[1]["deleted"] is True
    assert members[1]["profile_image"] is None

    patched = await client.patch(
        f"/api/character-chats/{chat_id}",
        json={"title": "Tavern Talk", "ui_skin": "chronicle"},
        headers=_headers("charlie"),
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Tavern Talk"
    assert patched.json()["ui_skin"] == "chronicle"

    listed = await client.get("/api/character-chats", headers=_headers("charlie"))
    assert len(listed.json()) == 1

    deleted = await client.delete(f"/api/character-chats/{chat_id}", headers=_headers("charlie"))
    assert deleted.status_code == 204
    after = await client.get(f"/api/character-chats/{chat_id}", headers=_headers("charlie"))
    assert after.status_code == 404


@pytest.mark.asyncio
async def test_send_group_continue_and_retry_without_duplicating(client, setup_test_db):
    _, ids = await _seed_user_with_chars("dana", 2)
    created = await client.post(
        "/api/character-chats", json={"character_ids": ids}, headers=_headers("dana")
    )
    chat_id = created.json()["id"]

    async def _failing_stream(*_args, **_kwargs):
        raise RuntimeError("LLM down")
        yield ""

    with patch.object(GameMasterLLM, "stream_simple_task", new=_failing_stream):
        failed = await client.post(
            f"/api/character-chats/{chat_id}/messages",
            json={"content": "Hello both!"},
            headers=_headers("dana"),
        )
        assert failed.status_code == 200
        assert "event: error" in failed.text

    # User message was saved before the LLM failure
    async def _ok_stream(*_args, **_kwargs):
        yield "@c1: Hi Gamer!\n"
        yield "@c2: Good to see you."

    with patch.object(GameMasterLLM, "stream_simple_task", new=_ok_stream):
        retried = await client.post(
            f"/api/character-chats/{chat_id}/retry",
            headers=_headers("dana"),
        )
        assert retried.status_code == 200
        assert "event: done" in retried.text

    async with TestSessionLocal() as db:
        rows = list(
            (
                await db.execute(
                    select(CharacterChatMessage)
                    .where(CharacterChatMessage.chat_id == chat_id)
                    .order_by(CharacterChatMessage.created_at.asc(), CharacterChatMessage.id.asc())
                )
            ).scalars()
        )
    assert [r.sender for r in rows] == ["user", "character", "character"]
    assert rows[0].text == "Hello both!"
    assert rows[1].text == "Hi Gamer!"
    assert rows[2].text == "Good to see you."

    # Group continue ("Let them talk") adds only character replies
    with patch.object(GameMasterLLM, "stream_simple_task", new=_ok_stream):
        cont = await client.post(
            f"/api/character-chats/{chat_id}/messages",
            json={"continue_group": True},
            headers=_headers("dana"),
        )
        assert cont.status_code == 200
        assert "event: done" in cont.text

    exported = await client.get(f"/api/character-chats/{chat_id}/export", headers=_headers("dana"))
    assert exported.status_code == 200
    assert "Hi Gamer!" in exported.text


@pytest.mark.asyncio
async def test_concurrent_send_returns_409(client, setup_test_db):
    _, ids = await _seed_user_with_chars("erin", 1)
    created = await client.post(
        "/api/character-chats", json={"character_ids": ids}, headers=_headers("erin")
    )
    chat_id = created.json()["id"]

    assert await try_acquire_chat_lock(chat_id) is True
    try:
        res = await client.post(
            f"/api/character-chats/{chat_id}/messages",
            json={"content": "Ping"},
            headers=_headers("erin"),
        )
        assert res.status_code == 409
    finally:
        await release_chat_lock(chat_id)
