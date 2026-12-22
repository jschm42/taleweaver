"""API tests for Talewyrd K2 routes (/api/cards, /api/decks, /api/duels) and settings toggle."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from backend.core.auth import create_access_token
from backend.engine.cards.match_formats import MatchFormat
from backend.engine.cards.roll_off import Throw
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.user import User
from backend.models.user_character import UserCharacter
from tests.conftest import TestSessionLocal


async def _set_talewyrd_enabled(enabled: bool, whisper_model: str = "small") -> None:
    async with TestSessionLocal() as db:
        row = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        if row is None:
            row = ServerSettings(id=SERVER_SETTINGS_ID)
            db.add(row)
        row.game_settings = {"whisper_model": whisper_model, "talewyrd_enabled": enabled}
        await db.commit()


async def _auth_headers(username: str, role: str = "user") -> dict[str, str]:
    async with TestSessionLocal() as db:
        user = User(username=username, hashed_password="x", role=role)
        db.add(user)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.mark.asyncio
async def test_talewyrd_feature_flag_blocks_when_off_and_preserves_whisper_model(
    client: AsyncClient,
):
    # Arrange: disabled by default
    await _set_talewyrd_enabled(False, whisper_model="medium")
    user_headers = await _auth_headers("tw_flag_user")
    admin_headers = await _auth_headers("tw_admin_cards", role="admin")

    # Act & Assert: all Talewyrd APIs return 403 while off
    assert (await client.get("/api/cards", headers=user_headers)).status_code == 403
    assert (await client.get("/api/decks", headers=user_headers)).status_code == 403
    assert (await client.get("/api/duels", headers=user_headers)).status_code == 403

    # Admin enables Talewyrd via partial POST /api/settings/game
    resp = await client.post(
        "/api/settings/game", json={"talewyrd_enabled": True}, headers=admin_headers
    )
    assert resp.status_code == 200

    # Whisper model must be preserved
    async with TestSessionLocal() as db:
        server = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        assert server is not None
        assert (server.game_settings or {}).get("whisper_model") == "medium"
        assert (server.game_settings or {}).get("talewyrd_enabled") is True


@pytest.mark.asyncio
async def test_cards_decks_duels_lifecycle_and_owner_isolation(
    client: AsyncClient,
):
    # Arrange
    await _set_talewyrd_enabled(True)
    user_headers = await _auth_headers("tw_owner_player")
    other_headers = await _auth_headers("tw_other_player")

    # 1. Cards list contains the 200 base cards
    cards_resp = await client.get("/api/cards", headers=user_headers)
    assert cards_resp.status_code == 200
    assert len(cards_resp.json()["cards"]) == 200

    # 2. Clone starter deck & validate
    clone_resp = await client.post(
        "/api/decks/from-starter/STARTER_EMBER_QUICK", headers=user_headers
    )
    assert clone_resp.status_code == 201
    deck = clone_resp.json()
    deck_id = deck["id"]
    assert deck["validation"]["valid"] is True

    # 3. Create opponent character in "My characters"
    char_resp = await client.post(
        "/api/characters",
        json={"sheet": {"name": "Mira Vex", "role": "Card shark"}},
        headers=user_headers,
    )
    assert char_resp.status_code == 201
    char_id = char_resp.json()["id"]

    # 4. Start a portal duel saving opponent favorite deck
    with (
        patch(
            "backend.api.routes.duels_api.generate_opponent_line",
            new=AsyncMock(return_value="Ready to roll?"),
        ),
        patch("backend.api.routes.duels_api.roll_off", return_value=[Throw(3, 3), Throw(2, 5)]),
    ):
        duel_resp = await client.post(
            "/api/duels",
            json={
                "player_deck_id": deck_id,
                "opponent_character_id": char_id,
                "opponent_deck_mode": "starter",
                "opponent_deck_id": "STARTER_BASTION_QUICK",
                "save_favorite_deck": True,
                "skill": "adept",
                "style": "cautious",
                "variant": "quick",
                "dice": ["WEIGHTED_D6", "STD_D6", "STD_D6"],
                "fighter_remarks": True,
                "in_character": True,
            },
            headers=user_headers,
        )
    assert duel_resp.status_code == 201
    duel = duel_resp.json()
    # No language model is set up here: the duel starts and says so.
    assert duel["fighter_remarks_failed"] is True
    assert (duel["in_character"], duel["in_character_failed"]) == (False, True)
    for side in ("you", "opponent"):
        bag = duel["match"][side]["dice_bag"]
        assert [die["name"] for die in bag] == ["Weighted d6", "Standard d6", "Standard d6"]
    duel_id = duel["id"]
    assert duel["latest_banter"] == "Ready to roll?"
    assert duel["match"]["opponent"]["hand"] == []
    assert [e["kind"] for e in duel["match"]["log"][:3]] == ["roll_off", "roll_off", "start"]
    # The opponent went first: its turn is over and the player, going second, holds 3 + 2 + 1 cards.
    assert duel["match"]["active_side"] == "player"
    assert duel["match"]["round_number"] == 1
    assert len(duel["match"]["you"]["hand"]) == 6
    assert duel["match"]["you"]["ember"] == 2

    # Character stores favorite_deck_id
    char_get = await client.get(f"/api/characters/{char_id}", headers=user_headers)
    assert char_get.json()["favorite_deck_id"] == "STARTER_BASTION_QUICK"

    # 5. Send a remark and end turn
    with patch(
        "backend.api.routes.duels_api.generate_opponent_line",
        new=AsyncMock(return_value="Bold move!"),
    ):
        rem_resp = await client.post(
            f"/api/duels/{duel_id}/remark",
            json={"message": "Watch this!"},
            headers=user_headers,
        )
        assert rem_resp.status_code == 200
        assert rem_resp.json()["latest_banter"] == "Bold move!"

        act_resp = await client.post(
            f"/api/duels/{duel_id}/action",
            json={"kind": "end_turn"},
            headers=user_headers,
        )
        assert act_resp.status_code == 200

    # 6. Owner isolation: another user gets 404 for deck & duel
    assert (await client.get(f"/api/decks/{deck_id}", headers=other_headers)).status_code == 404
    assert (await client.get(f"/api/duels/{duel_id}", headers=other_headers)).status_code == 404
    assert (
        await client.post(
            f"/api/duels/{duel_id}/action", json={"kind": "concede"}, headers=other_headers
        )
    ).status_code == 404

    # 7. Original owner concedes -> stats update
    concede_resp = await client.post(
        f"/api/duels/{duel_id}/action", json={"kind": "concede"}, headers=user_headers
    )
    assert concede_resp.status_code == 200
    assert concede_resp.json()["status"] == "lost"

    duels_list = await client.get("/api/duels", headers=user_headers)
    assert duels_list.json()["stats"]["total_losses"] == 1
    assert duels_list.json()["stats"]["by_opponent"][char_id]["losses"] == 1
    assert duels_list.json()["stats"]["by_deck"][deck_id]["losses"] == 1

    # 8. Deleting deck clears character favorite_deck_id when matching & cleans up duel
    assert (await client.delete(f"/api/decks/{deck_id}", headers=user_headers)).status_code == 204
    assert (await client.delete(f"/api/duels/{duel_id}", headers=user_headers)).status_code == 204


@pytest.mark.asyncio
async def test_duel_player_character_persistence_and_ownership(client: AsyncClient):
    # Arrange
    await _set_talewyrd_enabled(True)
    user_headers = await _auth_headers("tw_pchar_owner")
    other_headers = await _auth_headers("tw_pchar_other")

    deck_id = (
        await client.post("/api/decks/from-starter/STARTER_EMBER_QUICK", headers=user_headers)
    ).json()["id"]
    player_char_id = (
        await client.post(
            "/api/characters",
            json={"sheet": {"name": "Rowan Flint", "role": "Duelist"}},
            headers=user_headers,
        )
    ).json()["id"]
    opp_char_id = (
        await client.post(
            "/api/characters",
            json={"sheet": {"name": "Mira Vex", "role": "Card shark"}},
            headers=user_headers,
        )
    ).json()["id"]
    other_char_id = (
        await client.post(
            "/api/characters",
            json={"sheet": {"name": "Intruder", "role": "Rogue"}},
            headers=other_headers,
        )
    ).json()["id"]

    # Attach portrait URLs & opponent voice directly (POST /api/characters clears profile_image)
    async with TestSessionLocal() as db:
        row_player = await db.get(UserCharacter, player_char_id)
        assert row_player is not None
        row_player.sheet = {
            **(row_player.sheet or {}),
            "profile_image": "/data/characters/rowan.png",
        }

        row_opp = await db.get(UserCharacter, opp_char_id)
        assert row_opp is not None
        row_opp.sheet = {
            **(row_opp.sheet or {}),
            "profile_image": "/data/characters/mira.png",
            "voice": "Kore",
        }
        await db.commit()

    # Act & Assert: cannot pick another user's character as player_character_id
    bad_resp = await client.post(
        "/api/duels",
        json={
            "player_character_id": other_char_id,
            "player_deck_id": deck_id,
            "opponent_character_id": opp_char_id,
            "variant": "quick",
        },
        headers=user_headers,
    )
    assert bad_resp.status_code == 404

    with patch(
        "backend.api.routes.duels_api.generate_opponent_line",
        new=AsyncMock(return_value="Your move."),
    ):
        duel_resp = await client.post(
            "/api/duels",
            json={
                "player_character_id": player_char_id,
                "player_deck_id": deck_id,
                "opponent_character_id": opp_char_id,
                "variant": "quick",
            },
            headers=user_headers,
        )
    assert duel_resp.status_code == 201
    duel = duel_resp.json()
    assert duel["player_character_id"] == player_char_id
    assert duel["player_name"] == "Rowan Flint"
    assert duel["player_portrait"] == "/data/characters/rowan.png"
    assert duel["opponent_portrait"] == "/data/characters/mira.png"
    assert duel["opponent_voice"] == "Kore"

    fetched = (await client.get(f"/api/duels/{duel['id']}", headers=user_headers)).json()
    assert fetched["player_character_id"] == player_char_id
    assert fetched["player_name"] == "Rowan Flint"
    assert fetched["player_portrait"] == "/data/characters/rowan.png"
    assert fetched["opponent_voice"] == "Kore"

    listed = (await client.get("/api/duels", headers=user_headers)).json()
    assert listed["active_duels"][0]["player_name"] == "Rowan Flint"
    assert listed["active_duels"][0]["player_portrait"] == "/data/characters/rowan.png"


@pytest.mark.asyncio
async def test_a_balanced_match_refuses_uneven_decks(client: AsyncClient):
    # Arrange
    await _set_talewyrd_enabled(True)
    headers = await _auth_headers("tw_balanced_player")
    rival = await client.post("/api/characters", json={"sheet": {"name": "Mira"}}, headers=headers)
    body = {
        "player_deck_id": "STARTER_EMBER_STD",
        "opponent_character_id": rival.json()["id"],
        "opponent_deck_mode": "starter",
        "opponent_deck_id": "STARTER_BASTION_STD",
        "variant": "standard",
    }

    # Act: the starter decks lie close together, so the limit is lowered here.
    with (
        patch(
            "backend.api.routes.duels_api.generate_opponent_line", new=AsyncMock(return_value="Hi")
        ),
        patch.dict("backend.engine.cards.match_formats._MAX_GAP", {MatchFormat.BALANCED: 1}),
    ):
        refused = await client.post(
            "/api/duels", json={**body, "match_format": "balanced"}, headers=headers
        )
        played = await client.post("/api/duels", json=body, headers=headers)

    # Assert
    assert refused.status_code == 400
    assert "too uneven" in refused.json()["detail"]
    assert played.status_code == 201
    formats = (await client.get("/api/duels", headers=headers)).json()["match_formats"]
    assert [entry["max_power_gap"] for entry in formats] == [None, 10]
