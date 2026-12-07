"""Detail view data of the hero selection: profile texts, talents, actions, starting items."""

from types import SimpleNamespace

import pytest

from backend.engine.characters.hero_details import item_views, kit_entries, profile_details
from tests.test_selectable_heroes import _headers, _seed_adventure


def test_profile_details_lists_texts_talents_and_actions():
    # Arrange
    sheet = {
        "goal": "Find the book.",
        "character": "Stubborn.",
        "talents": [{"id": "FIREBOLT", "name": "Firebolt", "cost": 5, "cost_type": "mana"}],
        "special_actions": [{"id": "SMASH", "name": "Smash", "description": "Hits hard."}],
    }

    # Act
    details = profile_details(sheet)

    # Assert
    assert details["goal"] == "Find the book."
    assert details["personality"] == "Stubborn."
    assert details["talents"][0]["name"] == "Firebolt"
    assert details["talents"][0]["cost"] == 5
    assert [a["name"] for a in details["special_actions"]] == ["Smash"]


def test_kit_entries_list_worn_items_first_without_duplicates():
    # Act
    entries = kit_entries(["ROPE", "SWORD"], {"MainHand": "SWORD"})

    # Assert
    assert entries == [("SWORD", "MainHand"), ("ROPE", None)]


def test_item_views_skip_ids_the_adventure_lacks():
    # Arrange
    rope = SimpleNamespace(name="Rope", description="Long.", image_url=None, item_type="STATIC")

    # Act
    views = item_views([("ROPE", None), ("GONE", None)], {"ROPE": rope})

    # Assert
    assert [(v["id"], v["name"], v["slot"]) for v in views] == [("ROPE", "Rope", None)]


@pytest.mark.asyncio
async def test_heroes_endpoint_carries_items_and_talents(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure(roster=True)

    # Act
    resp = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("heroes"))

    # Assert
    assert resp.status_code == 200, resp.text
    heroes = {hero["id"]: hero for hero in resp.json()["heroes"]}
    assert [item["name"] for item in heroes["HERO"]["items"]] == ["Sword"]
    assert [item["id"] for item in heroes["MAGE"]["items"]] == ["STAFF"]
    assert [talent["name"] for talent in heroes["MAGE"]["talents"]] == ["Firebolt"]
