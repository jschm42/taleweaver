"""Items the Game Master hands out keep the data the world defines for them."""

import pytest

from backend.engine.rules.rule_engine import GameEvent, InventoryItem, RuleEngine
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal
from tests.test_dynamic_items import _seed_game_context

pytestmark = pytest.mark.asyncio

CLUE = "Table nine. Ask for the violet order."


async def _grant(db, item: InventoryItem, inventory=None):
    user, _adv, avatar, state = await _seed_game_context(db)
    avatar.inventory = inventory or []
    db.add(
        WorldEntity(
            id="MATCHBOOK",
            session_id=state.session_id,
            entity_type="OBJECT",
            item_type="READABLE",
            name="Matchbook",
            description="A grey matchbook.",
            current_scene_id="START",
            stat_modifier_wisdom=1,
            metadata_json={"text_log_content": CLUE, "on_read_text": "You read it."},
        )
    )
    await db.commit()
    manager = GameTurnManager(db, state.session_id, user)
    await manager.initialize()
    event = GameEvent(narrative_description="", new_inventory_items=[item])
    assert await manager._enforce_no_dynamic_item_generation(event) == []
    RuleEngine._apply_inventory_additions(manager.avatar, event.new_inventory_items)
    return manager.avatar.inventory


async def test_granted_item_is_the_world_item(setup_test_db):
    async with TestSessionLocal() as db:
        [entry] = await _grant(
            db,
            InventoryItem(
                id="matchbook",
                name="Brown matches",
                description="A brown matchbook.",
                item_type="PICKABLE",
                hp_change=50,
            ),
        )
    assert entry["id"] == "MATCHBOOK"
    assert (entry["name"], entry["description"]) == ("Matchbook", "A grey matchbook.")
    assert entry["item_type"] == "READABLE"
    assert entry["metadata_json"]["text_log_content"] == CLUE
    assert entry["stat_modifier_wisdom"] == 1
    assert "hp_change" not in entry


async def test_reworded_carried_item_keeps_its_data(setup_test_db):
    held = {
        "id": "MATCHBOOK",
        "name": "Matchbook",
        "item_type": "READABLE",
        "metadata_json": {"text_log_content": CLUE},
    }
    async with TestSessionLocal() as db:
        [entry] = await _grant(db, InventoryItem(id="MATCHBOOK", name="Wet matchbook"), [held])
    assert entry["name"] == "Wet matchbook"
    assert entry["metadata_json"]["text_log_content"] == CLUE


async def test_known_entry_stays_out_of_the_llm_schema():
    assert "known_entry" not in str(InventoryItem.model_json_schema())
