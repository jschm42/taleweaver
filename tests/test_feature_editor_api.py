"""Editor API of the feature switches: overview with content, saving through the adventure."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from backend.models.adventure_template import AdventureTemplate
from backend.models.game_session import GameSession
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


def _module(overview: dict, feature_id: str) -> dict:
    return next(m for m in overview["modules"] if m["id"] == feature_id)


@pytest.mark.asyncio
async def test_overview_reports_state_content_and_applies(auth_client, setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(AdventureTemplate(id="vault", title="Vault", owner_id=owner.id))
        db.add(AdventureTemplate(id="other", title="Other", owner_id="someone-else"))
        db.add(
            WorldScene(
                id="DOCK",
                template_id="vault",
                label="Dock",
                description="d",
                is_fast_travel_point=True,
            )
        )
        db.add(
            WorldEntity(
                id="GUARD",
                template_id="vault",
                entity_type="NPC",
                name="Guard",
                description="d",
                current_scene_id="DOCK",
                metadata_json={"memory_slots": 2},
            )
        )
        await db.commit()

    # Act
    overview = (await auth_client.get("/api/adventures/vault/editor/features")).json()
    foreign = await auth_client.get("/api/adventures/other/editor/features")

    # Assert
    assert _module(overview, "npc_memory") == {
        **_module(overview, "npc_memory"),
        "state": "auto",
        "has_content": True,
        "enabled": True,
    }
    assert _module(overview, "cutscenes")["has_content"] is False
    assert _module(overview, "cutscenes")["enabled"] is False
    assert foreign.status_code == 404


@pytest.mark.asyncio
async def test_saving_a_switch_through_the_adventure_update(auth_client, setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(AdventureTemplate(id="vault2", title="Vault", owner_id=owner.id))
        await db.commit()

    # Act
    saved = await auth_client.patch(
        "/api/adventures/vault2",
        json={"features": {"npc_memory": "OFF", "audio": "maybe", "cutscenes": "on"}},
    )
    overview = (await auth_client.get("/api/adventures/vault2/editor/features")).json()

    # Assert
    assert saved.status_code == 200
    assert _module(overview, "npc_memory")["state"] == "off"
    assert _module(overview, "npc_memory")["enabled"] is False
    assert _module(overview, "cutscenes")["enabled"] is True
    assert _module(overview, "audio")["state"] == "auto"


@pytest.mark.asyncio
async def test_estimate_without_a_session_says_so(auth_client, setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(AdventureTemplate(id="estim", title="Estimate", owner_id=owner.id))
        await db.commit()

    # Act
    response = await auth_client.post(
        "/api/adventures/estim/editor/features/estimate", json={"features": {"audio": "off"}}
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {"available": False, "reason": "no_session"}


@pytest.mark.asyncio
async def test_estimate_never_measures_another_users_session(auth_client, setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(AdventureTemplate(id="estim2", title="Estimate", owner_id=owner.id))
        db.add(
            GameSession(
                id="foreign-session",
                user_id="someone-else",
                avatar_id="foreign-avatar",
                template_id="estim2",
                status="active",
            )
        )
        await db.commit()

    # Act
    response = await auth_client.post(
        "/api/adventures/estim2/editor/features/estimate", json={"features": None}
    )

    # Assert
    assert response.json() == {"available": False, "reason": "no_session"}


def _schema_tokens(estimate: dict) -> int:
    block = next(b for b in estimate["blocks"] if b["key"] == "mechanics_schema")
    assert block["pass"] == "pass1"
    return block["tokens"]


@pytest.mark.asyncio
async def test_estimate_of_a_started_adventure_follows_the_draft_switch(auth_client, setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(
            AdventureTemplate(
                id="measured",
                title="Measured",
                owner_id=owner.id,
                version="2.0.0",
                is_ready=True,
                creation_status="Ready",
                original_manifest={"version": "2.0.0", "start_scene_id": "HALL"},
            )
        )
        await db.flush()
        db.add(WorldScene(id="HALL", template_id="measured", label="Hall", description="A hall."))
        db.add(
            WorldEntity(
                id="WARDEN",
                template_id="measured",
                entity_type="NPC",
                name="Warden",
                description="d",
                current_scene_id="HALL",
                metadata_json={"memory_slots": 2},
            )
        )
        await db.commit()
    started = await auth_client.post("/api/adventures/measured/sessions/start")
    assert started.status_code == 201, started.text

    # Act
    on = (
        await auth_client.post(
            "/api/adventures/measured/editor/features/estimate", json={"features": None}
        )
    ).json()
    off = (
        await auth_client.post(
            "/api/adventures/measured/editor/features/estimate",
            json={"features": {"npc_memory": "off"}},
        )
    ).json()

    # Assert
    assert on["available"] is True
    assert on["pass_totals"]["total"] == on["pass_totals"]["pass1"] + on["pass_totals"]["pass2"]
    assert _schema_tokens(off) < _schema_tokens(on)
