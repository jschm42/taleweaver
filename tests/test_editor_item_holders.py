"""Assigning an item in the editor moves it: the previous holder no longer lists it."""

import pytest
from sqlalchemy import select

from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

TEMPLATE_ID = "adv-holders"
BASE = f"/api/adventures/{TEMPLATE_ID}/editor"


def _hero(hero_id: str, *items: str) -> dict:
    return {"id": hero_id, "name": hero_id.title(), "starting_inventory": list(items)}


def _npc(npc_id: str, *items: str) -> WorldEntity:
    return WorldEntity(id=npc_id, template_id=TEMPLATE_ID, entity_type="NPC", name=npc_id.title(),
                       description="x", current_scene_id="HALL", inventory=list(items))  # fmt: skip


def _item(item_id: str, scene: str = "INVENTORY", **extra) -> WorldEntity:
    return WorldEntity(id=item_id, template_id=TEMPLATE_ID, entity_type="OBJECT",
                       name=item_id.title(), description="x", current_scene_id=scene,
                       is_in_inventory=scene == "INVENTORY",
                       **{"item_type": "DEFAULT", **extra})  # fmt: skip


@pytest.fixture
async def world(auth_client):
    """MARA holds SWORD and GEM, CHEST holds COIN, both heroes start with ROPE."""
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(
            AdventureTemplate(
                id=TEMPLATE_ID, title="Holders", owner_id=user.id, is_ready=True,
                character_presets=[_hero("ANNA", "ROPE"), _hero("BEN", "ROPE")],
                character_selection={"roster_version": 2, "default_hero_id": "ANNA"},
            )
        )  # fmt: skip
        db.add_all(
            [
                WorldScene(id="HALL", template_id=TEMPLATE_ID, label="Hall", description="x"),
                WorldScene(id="VAULT", template_id=TEMPLATE_ID, label="Vault", description="x"),
                _npc("MARA", "SWORD", "GEM"),
                _npc("TOM"),
                _item("SWORD"),
                _item("GEM"),
                _item("ROPE"),
                _item("COIN", "VAULT"),
                _item("CHEST", "VAULT", item_type="CONTAINER", inventory=[{"id": "COIN"}]),
            ]
        )
        await db.commit()
    return auth_client


async def _entity(entity_id: str) -> WorldEntity:
    async with TestSessionLocal() as db:
        query = select(WorldEntity).where(
            WorldEntity.template_id == TEMPLATE_ID, WorldEntity.id == entity_id
        )
        return (await db.execute(query)).scalar_one()


async def _hero_items() -> dict[str, list[str]]:
    async with TestSessionLocal() as db:
        adventure = await db.get(AdventureTemplate, TEMPLATE_ID)
        return {h["id"]: h["starting_inventory"] for h in adventure.character_presets}


async def _set_inventory(client, kind: str, entity_id: str, items: list[str]) -> None:
    res = await client.patch(
        f"{BASE}/entity",
        json={"target_type": kind, "target_id": entity_id, "inventory": items},
    )
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_npc_takes_an_item_from_another_npc(world):
    # Act
    await _set_inventory(world, "npc", "TOM", ["SWORD"])

    # Assert
    assert (await _entity("TOM")).inventory == ["SWORD"]
    assert (await _entity("MARA")).inventory == ["GEM"]


@pytest.mark.asyncio
async def test_npc_takes_an_item_from_a_container_and_from_every_character(world):
    # Act
    await _set_inventory(world, "npc", "TOM", ["COIN", "ROPE"])

    # Assert
    assert (await _entity("CHEST")).inventory == []
    assert await _hero_items() == {"ANNA": [], "BEN": []}
    coin = await _entity("COIN")
    assert (coin.current_scene_id, coin.is_in_inventory) == ("INVENTORY", True)


@pytest.mark.asyncio
async def test_container_takes_an_item_from_an_npc_into_its_scene(world):
    # Act
    await _set_inventory(world, "object", "CHEST", ["COIN", "GEM"])

    # Assert
    assert (await _entity("MARA")).inventory == ["SWORD"]
    gem = await _entity("GEM")
    assert (gem.current_scene_id, gem.is_in_inventory) == ("VAULT", False)


@pytest.mark.asyncio
async def test_character_takes_an_item_from_an_npc_but_shares_with_other_characters(world):
    # Act
    presets = [_hero("ANNA", "ROPE", "SWORD"), _hero("BEN", "ROPE", "SWORD")]
    res = await world.put(f"{BASE}/heroes", json={"presets": presets})

    # Assert
    assert res.status_code == 200, res.text
    assert (await _entity("MARA")).inventory == ["GEM"]
    assert await _hero_items() == {"ANNA": ["ROPE", "SWORD"], "BEN": ["ROPE", "SWORD"]}


@pytest.mark.asyncio
async def test_saving_without_new_items_takes_nothing(world):
    # Arrange: an older adventure lists GEM twice
    async with TestSessionLocal() as db:
        db.add(_npc("OLD", "GEM"))
        await db.commit()

    # Act
    await _set_inventory(world, "npc", "OLD", ["GEM"])

    # Assert
    assert (await _entity("MARA")).inventory == ["SWORD", "GEM"]


@pytest.mark.asyncio
async def test_new_npc_created_with_an_item_takes_it(world):
    # Act
    res = await world.post(
        f"{BASE}/entity",
        json={
            "entity_id": "EVE", "entity_type": "NPC", "scene_id": "HALL",
            "name": "Eve", "description": "x", "inventory": ["SWORD"],
        },
    )  # fmt: skip

    # Assert
    assert res.status_code == 200, res.text
    assert (await _entity("MARA")).inventory == ["GEM"]


@pytest.mark.asyncio
async def test_copy_given_to_another_npc_leaves_the_original_holder_alone(world):
    # Act
    res = await world.post(f"{BASE}/entity/SWORD/clone")
    new_id = res.json()["new_id"]
    await _set_inventory(world, "npc", "TOM", [new_id])

    # Assert
    assert new_id == "SWORD_1"
    assert (await _entity("TOM")).inventory == ["SWORD_1"]
    assert (await _entity("MARA")).inventory == ["SWORD", "GEM"]
