"""Unit and API tests for Talewyrd deck-wide card art generation."""

from __future__ import annotations

import asyncio
import io
import os
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from PIL import Image

from backend.api.routes import deck_art_api
from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.engine.cards.art import card_art_prompt, deck_art_dir, remove_card_art
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.user import User
from tests.conftest import TestSessionLocal


@pytest.fixture(autouse=True)
def _isolate_data_and_jobs(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(deck_art_api, "session_factory", TestSessionLocal)
    deck_art_api.deck_art_jobs._jobs.clear()
    deck_art_api.deck_art_jobs._cancelled.clear()
    return tmp_path


async def _configure_server(
    *,
    talewyrd_enabled: bool = True,
    with_t2i: bool = True,
) -> None:
    async with TestSessionLocal() as db:
        row = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        if row is None:
            row = ServerSettings(id=SERVER_SETTINGS_ID)
            db.add(row)
        row.game_settings = {"whisper_model": "tiny", "talewyrd_enabled": talewyrd_enabled}
        row.t2i_settings = (
            {"provider": "ollama", "simple_model_provider": "ollama", "simple_model": "flux"}
            if with_t2i
            else None
        )
        row.image_styles_catalog = [
            {"id": "ink", "name": "Dark Ink", "instruction": "dark fantasy ink illustration"}
        ]
        await db.commit()


async def _auth_headers(username: str) -> tuple[str, dict[str, str]]:
    async with TestSessionLocal() as db:
        user = User(username=username, hashed_password="x", role="user")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
    return user_id, {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 120, 40)).save(buf, format="PNG")
    return buf.getvalue()


def test_card_art_prompt_and_path_containment(tmp_path):
    # Arrange
    card = next(iter(BASE_SET_CARDS.values()))
    prompt = card_art_prompt(card)
    assert card.name in prompt
    assert "no card frame" in prompt

    folder = deck_art_dir("user-abc")
    own_file = os.path.join(folder, "old.png")
    with open(own_file, "wb") as f:
        f.write(_png())

    outside = tmp_path / "outside.png"
    outside.write_bytes(_png())

    # Act & Assert
    remove_card_art("user-abc", "/data/decks/user-abc/old.png")
    assert not os.path.exists(own_file)

    remove_card_art("user-abc", "/data/outside.png")
    assert outside.exists()


@pytest.mark.asyncio
async def test_deck_image_generation_requires_t2i_and_flag(client: AsyncClient):
    # Arrange: disabled flag -> 403
    await _configure_server(talewyrd_enabled=False, with_t2i=True)
    _, headers = await _auth_headers("art_flag_user")
    assert (
        await client.post("/api/decks/missing/generate-images", json={}, headers=headers)
    ).status_code == 403

    # Enabled without T2I -> 400
    await _configure_server(talewyrd_enabled=True, with_t2i=False)
    clone = await client.post("/api/decks/from-starter/STARTER_EMBER_QUICK", headers=headers)
    assert clone.status_code == 201
    deck_id = clone.json()["id"]

    resp = await client.post(
        f"/api/decks/{deck_id}/generate-images",
        json={"quality": "simple"},
        headers=headers,
    )
    assert resp.status_code == 400


async def _wait_for_job(client: AsyncClient, deck_id: str, headers: dict[str, str]) -> dict:
    # Let background tasks finish before polling so StaticPool's shared SQLite connection
    # does not roll back an uncommitted insert when the status request closes its session.
    while deck_art_api._background_tasks:
        await asyncio.gather(*list(deck_art_api._background_tasks), return_exceptions=True)
    resp = await client.get(f"/api/decks/{deck_id}/generate-images/status", headers=headers)
    return resp.json()["job"]


@pytest.mark.asyncio
async def test_deck_image_generation_job_deduplicates_skips_and_overwrites(
    client: AsyncClient, tmp_path
):
    # Arrange
    await _configure_server(talewyrd_enabled=True, with_t2i=True)
    user_id, headers = await _auth_headers("art_owner")
    _, other_headers = await _auth_headers("art_other")

    created = await client.post(
        "/api/decks",
        json={
            "name": "Tiny Art Deck",
            "variant": "quick",
            "cards": [
                {"card_id": "CINDER_SPRITE", "count": 2},
                {"card_id": "SPARK_BOLT", "count": 1},
            ],
        },
        headers=headers,
    )
    assert created.status_code == 201
    deck_id = created.json()["id"]

    # Owner check
    assert (
        await client.post(f"/api/decks/{deck_id}/generate-images", json={}, headers=other_headers)
    ).status_code == 404

    counter = {"n": 0}

    async def fake_generate(**kwargs):
        counter["n"] += 1
        rel = f"decks/{user_id}/card_{counter['n']}.png"
        full = tmp_path / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(_png())
        return f"/data/{rel}"

    # Act 1: generates exactly 2 unique cards (deduplicates CINDER_SPRITE x2)
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ):
        start_resp = await client.post(
            f"/api/decks/{deck_id}/generate-images",
            json={"image_style": "Dark Ink", "quality": "simple", "overwrite_existing": False},
            headers=headers,
        )
        assert start_resp.status_code == 202
        job = await _wait_for_job(client, deck_id, headers)

    assert (job["status"], job["total"], job["completed"], job["skipped"], job["failed"]) == (
        "completed",
        2,
        2,
        0,
        0,
    )

    # Base card rules stay authoritative & readonly, with overlaid image_url/image_style
    cinder = (await client.get("/api/cards/CINDER_SPRITE", headers=headers)).json()
    assert cinder["readonly"] is True
    assert cinder["definition"]["name"] == "Cinder Sprite"
    assert cinder["definition"]["image_style"] == "Dark Ink"
    assert cinder["definition"]["image_url"].startswith(f"/data/decks/{user_id}/")
    old_cinder_file = tmp_path / cinder["definition"]["image_url"].removeprefix("/data/")
    assert old_cinder_file.exists()

    # Act 2: without overwrite, both cards are skipped
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ) as mock_gen:
        await client.post(
            f"/api/decks/{deck_id}/generate-images",
            json={"overwrite_existing": False},
            headers=headers,
        )
        job2 = await _wait_for_job(client, deck_id, headers)
        assert mock_gen.await_count == 0
    assert (job2["skipped"], job2["completed"]) == (2, 0)

    # Act 3: with overwrite=True, both cards are redrawn and old file is cleaned up
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ) as mock_gen:
        await client.post(
            f"/api/decks/{deck_id}/generate-images",
            json={"overwrite_existing": True},
            headers=headers,
        )
        job3 = await _wait_for_job(client, deck_id, headers)
        assert mock_gen.await_count == 2
    assert job3["completed"] == 2
    assert not old_cinder_file.exists()


@pytest.mark.asyncio
async def test_active_duel_refreshes_newly_generated_deck_art(client: AsyncClient, tmp_path):
    # Arrange: enable Talewyrd + T2I, clone starter deck, create opponent, start duel BEFORE art
    await _configure_server(talewyrd_enabled=True, with_t2i=True)
    user_id, headers = await _auth_headers("art_duel_refresh_user")
    clone = await client.post("/api/decks/from-starter/STARTER_EMBER_QUICK", headers=headers)
    assert clone.status_code == 201
    deck_id = clone.json()["id"]

    char_resp = await client.post(
        "/api/characters",
        json={"sheet": {"name": "Kaelen Ash", "role": "Rival"}},
        headers=headers,
    )
    assert char_resp.status_code == 201
    char_id = char_resp.json()["id"]

    with patch(
        "backend.api.routes.duels_api.generate_opponent_line",
        new=AsyncMock(return_value="Show me your cards!"),
    ):
        duel_resp = await client.post(
            "/api/duels",
            json={
                "player_deck_id": deck_id,
                "opponent_character_id": char_id,
                "opponent_deck_mode": "starter",
                "opponent_deck_id": "STARTER_BASTION_QUICK",
                "variant": "quick",
            },
            headers=headers,
        )
    assert duel_resp.status_code == 201
    duel_data = duel_resp.json()
    duel_id = duel_data["id"]
    initial_hand_ids = [card["id"] for card in duel_data["match"]["you"]["hand"]]
    assert all(
        not card["image_url"] or card["image_url"].startswith("/card-art/")
        for card in duel_data["match"]["you"]["hand"]
    )

    counter = {"n": 0}

    async def fake_generate(**kwargs):
        counter["n"] += 1
        rel = f"decks/{user_id}/duel_card_{counter['n']}.png"
        full = tmp_path / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(_png())
        return f"/data/{rel}"

    # Act: generate artwork for the deck while the duel is already active
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ):
        start_resp = await client.post(
            f"/api/decks/{deck_id}/generate-images",
            json={"image_style": "Dark Ink", "quality": "simple", "overwrite_existing": False},
            headers=headers,
        )
        assert start_resp.status_code == 202
        job = await _wait_for_job(client, deck_id, headers)
    assert job["status"] == "completed"
    assert job["completed"] == job["total"]

    # Assert: GET /api/duels/{duel_id} refreshes both card_catalog and hand image_url
    refreshed = await client.get(f"/api/duels/{duel_id}", headers=headers)
    assert refreshed.status_code == 200
    match = refreshed.json()["match"]
    for cid in initial_hand_ids:
        assert match["card_catalog"][cid]["image_url"].startswith(f"/data/decks/{user_id}/")
        assert match["card_catalog"][cid]["image_style"] == "Dark Ink"
    assert all(
        card["image_url"] and card["image_url"].startswith(f"/data/decks/{user_id}/")
        for card in match["you"]["hand"]
    )


async def _wait_for_collection_job(client: AsyncClient, headers: dict[str, str]) -> dict:
    while deck_art_api._background_tasks:
        await asyncio.gather(*list(deck_art_api._background_tasks), return_exceptions=True)
    resp = await client.get("/api/cards/generate-images/status", headers=headers)
    return resp.json()["job"]


@pytest.mark.asyncio
async def test_collection_missing_card_image_generation_job(client: AsyncClient, tmp_path):
    # Arrange
    await _configure_server(talewyrd_enabled=True, with_t2i=True)
    user_id, headers = await _auth_headers("col_art_owner")
    _, other_headers = await _auth_headers("col_art_other")

    counter = {"n": 0}

    async def fake_generate(**kwargs):
        counter["n"] += 1
        rel = f"decks/{user_id}/col_card_{counter['n']}.png"
        full = tmp_path / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(_png())
        return f"/data/{rel}"

    # Act 1: pre-generate art for one card
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ):
        first = await client.post(
            "/api/cards/generate-images",
            json={
                "card_ids": ["CINDER_SPRITE"],
                "image_style": "Dark Ink",
                "quality": "simple",
                "overwrite_existing": False,
            },
            headers=headers,
        )
        assert first.status_code == 202
        first_job = await _wait_for_collection_job(client, headers)
    assert (first_job["status"], first_job["total"], first_job["completed"]) == ("completed", 1, 1)

    # Act 2: request 3 cards -> only the 2 missing cards are queued
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=fake_generate),
    ) as mock_gen:
        second = await client.post(
            "/api/cards/generate-images",
            json={
                "card_ids": ["CINDER_SPRITE", "SPARK_BOLT", "ASH_SCOUT"],
                "image_style": "Dark Ink",
                "quality": "simple",
                "overwrite_existing": False,
            },
            headers=headers,
        )
        assert second.status_code == 202
        second_job = await _wait_for_collection_job(client, headers)
        assert mock_gen.await_count == 2
    assert (second_job["status"], second_job["total"], second_job["completed"]) == (
        "completed",
        2,
        2,
    )

    # Verify all 3 cards carry image_url and image_style in GET /api/cards
    cards_resp = await client.get("/api/cards", headers=headers)
    by_id = {item["id"]: item["definition"] for item in cards_resp.json()["cards"]}
    for cid in ("CINDER_SPRITE", "SPARK_BOLT", "ASH_SCOUT"):
        assert by_id[cid]["image_url"].startswith(f"/data/decks/{user_id}/")
        assert by_id[cid]["image_style"] == "Dark Ink"

    # Act 3: requesting the same 3 cards again with overwrite_existing=False returns 400
    all_done = await client.post(
        "/api/cards/generate-images",
        json={
            "card_ids": ["CINDER_SPRITE", "SPARK_BOLT", "ASH_SCOUT"],
            "overwrite_existing": False,
        },
        headers=headers,
    )
    assert all_done.status_code == 400
    assert "already have artwork" in all_done.json()["detail"].lower()

    # Cancel endpoint works cleanly and status is isolated per user
    cancel_resp = await client.post("/api/cards/generate-images/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    other_status = await client.get("/api/cards/generate-images/status", headers=other_headers)
    assert other_status.status_code == 200
    assert other_status.json()["job"] is None
