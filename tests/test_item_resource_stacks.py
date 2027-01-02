"""Item resources that use up a stack item: a bow shoots the arrows the protagonist carries."""

from __future__ import annotations

import pytest
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.entity_transfer_service import (
    export_entity_bundle,
    import_entity_bundle,
)
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_exporter import _export_item_resource
from backend.engine.adventures.entity_bundle import unpack_entity_bundle
from backend.engine.blueprint.converters import item_resource
from backend.engine.interaction.item_resource_flow import check_and_spend_item_resource
from backend.engine.rules.item_payload import with_live_item_state
from backend.engine.rules.item_resources import normalize_item_resource
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal
from tests.test_item_resources import _FakeCombatHarness
from tests.test_item_stacks import _carried, _script, _var, _with_coins
from tests.test_item_stacks_authoring import _entity, _holder_world

LINK = {"label": "", "item_id": "COIN", "cost_per_use": 1, "empty_message": "No ammunition."}


def _sling(**resource) -> dict:
    return {
        "id": "SLING",
        "name": "Sling",
        "item_type": "WEAPON",
        "category": "RANGED",
        "hit_stat": "dexterity",
        "dice": "1d4",
        "cost_type": "stamina",
        "cost": 5,
        "effects": [],
        "metadata_json": {
            "resource": {**LINK, **resource},
            "on_depleted_script": "tw.vars.set('depleted', True)",
        },
    }


async def _with_sling(db, coins: int):
    """The hero carries coins and a sling that shoots them."""
    manager = await _with_coins(db, coins)
    db.add(
        WorldEntity(
            id="SLING",
            session_id=manager.state.session_id,
            entity_type="OBJECT",
            item_type="WEAPON",
            name="Sling",
            description="A sling.",
            current_scene_id="INVENTORY",
            metadata_json=_sling()["metadata_json"],
        )
    )
    await db.flush()
    manager.avatar.equipment = {"MainHand": _sling()}
    flag_modified(manager.avatar, "equipment")
    return manager


def test_link_replaces_the_counter() -> None:
    assert normalize_item_resource({**LINK, "label": "Charges", "max": 6, "current": 6}) == LINK
    assert item_resource("stack coin | cost: 2 | empty: Dry.") == {
        "label": "",
        "item_id": "COIN",
        "cost_per_use": 2,
        "empty_message": "Dry.",
    }
    assert item_resource("Quiver: stack ARROWS")["label"] == "Quiver"
    assert item_resource("5")["label"] == "Charges"

    schema = WorldObjectSchema(
        id="SLING",
        name="Sling",
        description="A sling.",
        item_type="WEAPON",
        start_scene_id="HALL",
        spatial_position="on the wall",
        is_hidden=False,
        is_portable=True,
        resource={"item_id": "COIN"},
    )
    exported: dict = {}
    metadata = {"resource": schema.resource.model_dump()}
    _export_item_resource(exported, metadata, "WEAPON")
    assert exported["resource"] == {**LINK, "empty_message": ""}


@pytest.mark.asyncio
async def test_every_shot_takes_a_piece_off_the_carried_stack(setup_test_db) -> None:
    async with TestSessionLocal() as db:
        manager = await _with_sling(db, 2)
        manager.avatar.stamina = 50
        harness = _FakeCombatHarness(manager, manager.avatar, _sling())
        goblin = {"id": "GOBLIN", "name": "Goblin", "hp": 90, "ac": 10, "engaged": True}
        combat = {"target_id": "GOBLIN", "enemies": [goblin]}

        assert "error" not in await harness._player_attack(combat, "GOBLIN")
        assert _carried(manager) == {"COIN": 1}
        assert _var(manager, "removed") == [1, 1, 2]
        assert _var(manager, "depleted") is None

        last = await harness._player_attack(combat, "GOBLIN")
        assert "Your purse is empty." in last["text"]
        assert _carried(manager) == {}
        assert _var(manager, "depleted") is True

        # Refused without a piece, and the stamina is kept
        stamina = manager.avatar.stamina
        assert (await harness._player_attack(combat, "GOBLIN"))["error"] == "No ammunition."
        assert manager.avatar.stamina == stamina

        # A stack that was used up can be filled again
        await _script(manager, "tw.objects.add_quantity('COIN', 3)")
        assert "error" not in await harness._player_attack(combat, "GOBLIN")
        assert _carried(manager) == {"COIN": 2}


@pytest.mark.asyncio
async def test_too_few_pieces_take_nothing(setup_test_db) -> None:
    async with TestSessionLocal() as db:
        manager = await _with_sling(db, 2)
        spent = await check_and_spend_item_resource(manager, _sling(cost_per_use=3))
        assert not spent["allowed"]
        assert _carried(manager) == {"COIN": 2}


@pytest.mark.asyncio
async def test_sheet_prompt_and_scripts_read_the_stack(setup_test_db) -> None:
    async with TestSessionLocal() as db:
        manager = await _with_sling(db, 4)
        sheet = await AdventureLogic.build_sheet_snapshot(manager.avatar, manager.state, db)
        view = sheet["equipment"]["MainHand"]["resource"]
        assert (view["label"], view["current"], view["max"]) == ("Coin", 4, 0)
        prompt = MemoryManager.build_character_sheet(
            manager.avatar, entity_states=manager.state.entity_states
        )
        assert prompt["equipment"]["MainHand"]["resource"] == "Coin 4"
        empty = with_live_item_state(_sling(), {}, [])["resource"]
        assert (empty["label"], empty["current"], empty["is_empty"]) == ("Coin", 0, True)

        code = (
            "s = tw.objects.get('SLING')\n"
            "tw.vars.set('seen', [s.resource_current, s.spend(5), s.spend(), s.charges])\n"
            "tw.vars.set('refilled', [s.refill(2), s.refill(), s.resource_max])\n"
        )
        await _script(manager, code)
        assert _var(manager, "seen") == [4, False, True, 3]
        assert _var(manager, "refilled") == [5, 5, 0]
        assert _carried(manager) == {"COIN": 5}

        await _script(manager, "tw.objects.get('SLING').charges = 0")
        assert _carried(manager) == {}
        assert _var(manager, "depleted") is True


@pytest.mark.asyncio
async def test_a_consumable_tool_stays_when_the_stack_is_used_up(setup_test_db) -> None:
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 1)
        pipe = {
            "id": "PIPE",
            "name": "Pipe",
            "item_type": "CONSUMABLE",
            "metadata_json": {"resource": LINK, "hp_change": 1},
        }
        manager.avatar.inventory = [*manager.avatar.inventory, pipe]
        used = await execute_protagonist_consume(manager, "Pipe")
        assert used["message"].endswith("(Coin: 0 left)")
        assert [item["id"] for item in manager.avatar.inventory] == ["PIPE"]
        assert (await execute_protagonist_consume(manager, "Pipe"))["blocked"]


def test_validator_wants_another_item_with_a_stack() -> None:
    def codes(target: str) -> set[str]:
        room = {"start_scene_id": "CELL"}
        coin = {"id": "COIN", "name": "Coin", "item_type": "PICKABLE", **room}
        payload = {
            "adventure": {"title": "T"},
            "scenes": [{"id": "CELL", "label": "Cell"}],
            "objects": [
                {**coin, "stack": {"quantity": 3}},
                {"id": "ROPE", "name": "Rope", **room},
                {
                    "id": "SLING",
                    "name": "Sling",
                    "item_type": "WEAPON",
                    "resource": {"item_id": target},
                    **room,
                },
            ],
        }
        return {f.code for f in validate_adventure(payload) if f.code.startswith("resource_")}

    assert codes("COIN") == set()
    assert codes("ROPE") == codes("LOST") == codes("SLING") == {"resource_unknown_stack"}


@pytest.mark.asyncio
async def test_editor_stores_the_link_and_follows_a_rename(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        await _holder_world(db)
    url = "/api/adventures/tpl-held/editor/entity"

    async def patch(item_id: str, **fields) -> None:
        body = {"target_type": "object", "target_id": item_id, **fields}
        assert (await auth_client.patch(url, json=body)).status_code == 200

    await patch("ROPE", resource={"item_id": "COINS", "cost_per_use": 2})
    await patch("COINS", new_id="ARROWS")
    async with TestSessionLocal() as db:
        stored = (await _entity(db, "tpl-held", "ROPE")).metadata_json["resource"]
    assert stored == {"label": "", "item_id": "ARROWS", "cost_per_use": 2, "empty_message": ""}

    # Without its stack item the resource does not come along into another adventure
    async with TestSessionLocal() as db:
        held = await db.get(AdventureTemplate, "tpl-held")
        rope = await _entity(db, "tpl-held", "ROPE")
        bundle = unpack_entity_bundle(export_entity_bundle(held, rope))
        other = AdventureTemplate(id="tpl-other", title="Other", owner_id=held.owner_id)
        room = WorldScene(id="CELL", template_id="tpl-other", label="Cell", description="Cold")
        db.add_all([other, room])
        await db.flush()
        imported = await import_entity_bundle(db, other, bundle, target_scene_id="CELL")
        assert any("ARROWS" in warning for warning in imported.warnings)
        copy = await _entity(db, "tpl-other", imported.entity_id)
        assert "resource" not in copy.metadata_json
