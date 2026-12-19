"""API tests for Talewyrd single-card designer, AI generator, and single-card artwork routes."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from backend.core.auth import create_access_token
from backend.engine.cards.card_generator import CardAbilityDraftSchema, CardDraftSchema
from backend.engine.cards.models import CardKind, EffectType, Rarity, TargetType, Trigger
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.user import User
from tests.conftest import TestSessionLocal


async def _enable_talewyrd() -> None:
    async with TestSessionLocal() as db:
        row = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        if row is None:
            row = ServerSettings(id=SERVER_SETTINGS_ID)
            db.add(row)
        row.game_settings = {"talewyrd_enabled": True}
        row.t2i_settings = {"simple_model_provider": "comfyui", "simple_model": "flux-schnell"}
        await db.commit()


async def _auth_headers(username: str) -> dict[str, str]:
    async with TestSessionLocal() as db:
        user = User(username=username, hashed_password="x", role="user")
        db.add(user)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.mark.asyncio
async def test_custom_card_crud_metadata_guards_and_deck_cleanup(client: AsyncClient):
    # Arrange
    await _enable_talewyrd()
    owner = await _auth_headers("tw_designer_owner")
    other = await _auth_headers("tw_designer_other")

    payload = {
        "name": "Harbor Lantern",
        "set_id": "HARBOR",
        "kind": "FIGHTER",
        "cost": 2,
        "might": 2,
        "endurance": 3,
        "keywords": ["swift", "tough:2"],
        "abilities": [
            {
                "trigger": "ON_PLAY",
                "effect": "GRANT_KEYWORD",
                "target": "ALLY_FIGHTER",
                "amount": 1,
                "keyword": "spark:1",
            }
        ],
        "flavor": "A steady flame through salt fog.",
        "rarity": "UNCOMMON",
        "author": "Captain Jane",
        "copyright": "© 2026 Captain Jane",
        "version": "1.2",
        "image_prompt": "Glowing brass harbor lantern held by a cloaked lookout.",
    }

    # Act: create
    create_resp = await client.post("/api/cards", json=payload, headers=owner)
    assert create_resp.status_code == 201
    created = create_resp.json()
    card_id = created["id"]
    defn = created["definition"]
    assert defn["author"] == "Captain Jane"
    assert defn["copyright"] == "© 2026 Captain Jane"
    assert defn["version"] == "1.2"
    assert defn["keywords"] == ["SWIFT", "TOUGH:2"]
    assert "Swift, Tough 2." in defn["rules_text"]
    assert "grant Spark 1" in defn["rules_text"]

    # Duplicate explicit ID returns 409
    dup_id_resp = await client.post("/api/cards", json={**payload, "id": card_id}, headers=owner)
    assert dup_id_resp.status_code == 409

    # Owner isolation on update & delete
    assert (
        await client.put(f"/api/cards/{card_id}", json=payload, headers=other)
    ).status_code == 404
    assert (await client.delete(f"/api/cards/{card_id}", headers=other)).status_code == 404

    # Base set cards are protected
    base_id = (await client.get("/api/cards", headers=owner)).json()["cards"][0]["id"]
    assert (
        await client.put(f"/api/cards/{base_id}", json=payload, headers=owner)
    ).status_code == 403
    assert (await client.delete(f"/api/cards/{base_id}", headers=owner)).status_code == 403

    # Update metadata and stats
    update_resp = await client.put(
        f"/api/cards/{card_id}",
        json={**payload, "version": "2.0", "author": "Jane & Crew", "might": 3},
        headers=owner,
    )
    assert update_resp.status_code == 200
    updated_def = update_resp.json()["definition"]
    assert updated_def["version"] == "2.0"
    assert updated_def["author"] == "Jane & Crew"
    assert updated_def["might"] == 3

    # Duplicate base card creates editable own copy
    dup_resp = await client.post(f"/api/cards/{base_id}/duplicate", headers=owner)
    assert dup_resp.status_code == 201
    assert dup_resp.json()["readonly"] is False
    assert dup_resp.json()["definition"]["origin"] == "own"
    assert dup_resp.json()["definition"]["version"] == "1.0"

    # Put custom card in a deck, then delete card and verify deck cleanup
    clone_deck = await client.post("/api/decks/from-starter/STARTER_EMBER_QUICK", headers=owner)
    deck_id = clone_deck.json()["id"]
    add_resp = await client.post(
        f"/api/cards/{card_id}/add-to-decks",
        json={"deck_ids": [deck_id]},
        headers=owner,
    )
    assert add_resp.status_code == 200

    del_resp = await client.delete(f"/api/cards/{card_id}", headers=owner)
    assert del_resp.status_code == 204
    deck_after = (await client.get(f"/api/decks/{deck_id}", headers=owner)).json()
    assert all(entry["card_id"] != card_id for entry in deck_after["cards"])


@pytest.mark.asyncio
async def test_card_ai_idea_and_generate_return_normalized_draft_without_saving(
    client: AsyncClient,
):
    # Arrange
    await _enable_talewyrd()
    headers = await _auth_headers("tw_ai_designer")
    fake_draft = CardDraftSchema(
        name="Clockwork Raven",
        kind=CardKind.FIGHTER,
        cost=3,
        might=2,
        endurance=0,  # Should be clamped to 1 for fighters
        duration=4,  # Should be cleared for non-seals
        keywords=["spark:2", "INVALID_KW", "swift"],
        abilities=[
            CardAbilityDraftSchema(
                trigger=Trigger.ON_DIE_ASSIGNED,
                effect=EffectType.DAMAGE,
                target=TargetType.ENEMY_FIGHTER,
                amount=2,
                die_min=5,
            )
        ],
        flavor="Its wings tick like a pocket watch.",
        rarity=Rarity.RARE,
        image_prompt="Brass mechanical raven perched on a lantern post.",
    )
    fake_llm = MagicMock()
    fake_llm.aexecute_simple_task = AsyncMock(return_value='"A nimble brass scout."')
    fake_llm.aexecute_complex_task = AsyncMock(return_value=fake_draft)

    with patch("backend.api.routes.cards_designer_api._small_llm", return_value=(fake_llm, "m")):
        # Act: idea
        idea_resp = await client.post(
            "/api/cards/idea",
            json={"prompt": "mechanical bird", "kind": "FIGHTER"},
            headers=headers,
        )
        # Act: generate
        gen_resp = await client.post(
            "/api/cards/generate",
            json={"prompt": "mechanical bird", "kind": "FIGHTER", "min_cost": 2, "max_cost": 4},
            headers=headers,
        )

    # Assert
    assert idea_resp.status_code == 200
    assert idea_resp.json()["text"] == "A nimble brass scout."

    assert gen_resp.status_code == 200
    body = gen_resp.json()
    defn = body["definition"]
    assert defn["name"] == "Clockwork Raven"
    assert defn["endurance"] == 1
    assert defn["duration"] is None
    assert defn["keywords"] == ["SPARK:2", "SWIFT"]
    assert defn["origin"] == "generated"
    assert "Spark 2, Swift." in defn["rules_text"]
    assert body["budget"]["budget"] == 12.0

    # Must not persist to DB
    all_cards = (await client.get("/api/cards", headers=headers)).json()["cards"]
    assert all(c["definition"]["name"] != "Clockwork Raven" for c in all_cards)


@pytest.mark.asyncio
async def test_single_card_generate_image_persists_art_and_prompt(client: AsyncClient):
    # Arrange
    await _enable_talewyrd()
    headers = await _auth_headers("tw_single_art_user")
    create_resp = await client.post(
        "/api/cards",
        json={
            "name": "Salt Wisp",
            "kind": "TRICK",
            "cost": 1,
            "rarity": "COMMON",
            "flavor": "Vanishes before dawn.",
        },
        headers=headers,
    )
    card_id = create_resp.json()["id"]

    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(return_value="/data/decks/fake/salt_wisp.png"),
    ) as mock_gen:
        resp = await client.post(
            f"/api/cards/{card_id}/generate-image",
            json={
                "quality": "simple",
                "image_style": "Dark Fantasy",
                "image_prompt": "Translucent sea mist spirit floating above wet cobblestones.",
            },
            headers=headers,
        )

    assert resp.status_code == 200
    updated = resp.json()["definition"]
    assert updated["image_url"] == "/data/decks/fake/salt_wisp.png"
    assert updated["image_style"] == "Dark Fantasy"
    assert "wet cobblestones" in updated["image_prompt"]
    mock_gen.assert_awaited_once()
