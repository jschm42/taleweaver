"""API tests for copying an adventure NPC into the user's character library."""

from __future__ import annotations

import pytest
import uuid6
from httpx import AsyncClient

from backend.core.auth import create_access_token
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal


async def _create_user(username: str) -> tuple[str, dict[str, str]]:
    user_id = str(uuid6.uuid7())
    async with TestSessionLocal() as db:
        db.add(User(id=user_id, username=username, hashed_password="x", role="user"))
        await db.commit()
    return user_id, {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.mark.asyncio
async def test_copy_npc_to_library_maps_fields_and_enforces_ownership(client: AsyncClient):
    # Arrange
    owner_id, owner_headers = await _create_user("npc_copy_owner")
    _, other_headers = await _create_user("npc_copy_other")
    adv_id = str(uuid6.uuid7())

    async with TestSessionLocal() as db:
        db.add(
            AdventureTemplate(
                id=adv_id,
                owner_id=owner_id,
                title="Harbor Tales",
                teaser="Salt and secrets.",
                plot="Plot",
            )
        )
        db.add(
            WorldEntity(
                id="CAPTAIN_MARA",
                template_id=adv_id,
                session_id=None,
                entity_type="NPC",
                name="Captain Mara",
                description="A weather-beaten smuggler who knows every reef along the northern coast.",
                appearance="scarred woman, wool coat, brass compass",
                current_scene_id="DOCKS",
                npc_type="HUMANOID",
                goal="Recover the sunken manifest.",
                character="Wry, loyal to her crew, distrusts admirals.",
                voice="Aoede",
                hp=85,
                max_hp=110,
                stamina=90,
                mana=15,
                stat_modifier_strength=2,
                stat_modifier_charisma=4,
                metadata_json={"role": "Smuggler Captain", "companion": True},
            )
        )
        db.add(
            WorldEntity(
                id="BRASS_KEY",
                template_id=adv_id,
                session_id=None,
                entity_type="OBJECT",
                name="Brass Key",
                description="An old key.",
                current_scene_id="DOCKS",
            )
        )
        await db.commit()

    # Act: owner copies NPC
    resp = await client.post(
        "/api/characters/from-npc",
        json={"template_id": adv_id, "npc_id": "CAPTAIN_MARA"},
        headers=owner_headers,
    )
    assert resp.status_code == 201
    card = resp.json()
    sheet = card["sheet"]
    assert sheet["name"] == "Captain Mara"
    assert sheet["role"] == "Smuggler Captain"
    assert sheet["goal"] == "Recover the sunken manifest."
    assert sheet["voice"] == "Aoede"
    assert sheet["appearance"] == "scarred woman, wool coat, brass compass"
    assert sheet["hp"] == 110
    assert sheet["stamina"] == 90
    assert sheet["mana"] == 15
    assert sheet["strength"] == 12
    assert sheet["charisma"] == 14
    assert "humanoid" in sheet["tags"]
    assert "companion" in sheet["tags"]

    # Non-owner gets 404
    assert (
        await client.post(
            "/api/characters/from-npc",
            json={"template_id": adv_id, "npc_id": "CAPTAIN_MARA"},
            headers=other_headers,
        )
    ).status_code == 404

    # Non-NPC object gets 404
    assert (
        await client.post(
            "/api/characters/from-npc",
            json={"template_id": adv_id, "npc_id": "BRASS_KEY"},
            headers=owner_headers,
        )
    ).status_code == 404
