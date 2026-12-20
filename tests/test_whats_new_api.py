"""API tests for the per-user 'What's New' changelog endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import AsyncClient

from backend.api.routes.whats_new_api import load_whats_new_entries
from backend.core.auth import create_access_token
from backend.core.tts_preferences import WHATS_NEW_LAST_SEEN_KEY
from backend.models.user import User
from tests.conftest import TestSessionLocal


async def _auth_headers(username: str) -> dict[str, str]:
    async with TestSessionLocal() as db:
        user = User(username=username, hashed_password="x", role="user")
        db.add(user)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


def test_load_whats_new_entries_caps_at_five_and_handles_missing(tmp_path: Path):
    # Missing file returns empty list safely
    assert load_whats_new_entries(tmp_path / "missing.json") == []

    # More than 5 entries are capped at the latest 5
    data_file = tmp_path / "whats_new.json"
    items = [{"id": f"e{i}", "title": f"Update {i}", "body": "Notes"} for i in range(8)]
    data_file.write_text(json.dumps(items), encoding="utf-8")

    entries = load_whats_new_entries(data_file)
    assert len(entries) == 5
    assert [e.id for e in entries] == ["e0", "e1", "e2", "e3", "e4"]


@pytest.mark.asyncio
async def test_whats_new_unread_and_per_user_seen_state(client: AsyncClient):
    # Arrange
    alice = await _auth_headers("wn_alice")
    bob = await _auth_headers("wn_bob")

    # Act: fresh user sees unread=True and up to 5 entries
    resp = await client.get("/api/whats-new", headers=alice)
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["entries"]) == 5
    assert body["has_unread"] is True
    assert body["last_seen_id"] is None
    latest_id = body["latest_id"]
    assert latest_id == body["entries"][0]["id"]

    # Mark seen for Alice
    seen_resp = await client.put(
        "/api/whats-new/seen",
        json={"last_seen_id": latest_id},
        headers=alice,
    )
    assert seen_resp.status_code == 200
    assert seen_resp.json()["has_unread"] is False
    assert seen_resp.json()["last_seen_id"] == latest_id

    # Alice is now caught up
    alice_after = (await client.get("/api/whats-new", headers=alice)).json()
    assert alice_after["has_unread"] is False
    assert alice_after["last_seen_id"] == latest_id

    # Bob is unaffected and still unread
    bob_resp = (await client.get("/api/whats-new", headers=bob)).json()
    assert bob_resp["has_unread"] is True
    assert bob_resp["last_seen_id"] is None

    # Verify stored under player-scoped key in User.game_settings
    async with TestSessionLocal() as db:
        from sqlalchemy import select

        user = (await db.execute(select(User).where(User.username == "wn_alice"))).scalars().first()
        assert user is not None
        assert (user.game_settings or {}).get(WHATS_NEW_LAST_SEEN_KEY) == latest_id
