"""Item stacks: one item ID with a quantity, spread over places, split, merged and counted."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.session_starter import start_session
from backend.engine.interaction.container_put import put_items_into_container
from backend.engine.interaction.handover_flow import apply_item_handovers
from backend.engine.interaction.item_drop import drop_inventory_items
from backend.engine.interaction.item_stack_flow import settle_and_notify
from backend.engine.interaction.item_stack_placement import place_item_stacks
from backend.engine.interaction.npc_give import give_items_to_npc, typed_give_command
from backend.engine.party.companion_inventory import GIVE, TAKE, transfer_companion_items
from backend.engine.rules.item_stacks import (
    normalize_item_stack,
    split_amount,
    stack_quantity,
    store_item_stack,
)
from backend.engine.rules.rule_engine import GameEvent
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.turn.turn_pass_flow import run_guardrail_chain
from backend.models.adventure_template import AdventureTemplate
from backend.models.chat import ChatMessage
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

TEMPLATE = "stack-adventure"
COIN_HOOKS = {
    "on_stack_added_script": "tw.vars.set('added', [item_id, amount, quantity])",
    "on_stack_removed_script": "tw.vars.set('removed', [amount, quantity, old_quantity])",
    "on_stack_empty_text": "Your purse is empty.",
}


def _object(item_id: str, name: str, scene_id: str, item_type: str = "PICKABLE", **fields):
    return WorldEntity(
        id=item_id,
        template_id=TEMPLATE,
        entity_type="OBJECT",
        item_type=item_type,
        name=name,
        description=f"{name}.",
        current_scene_id=scene_id,
        **fields,
    )


async def _seed(db, coin_stack: dict | None = None) -> GameTurnManager:
    """HALL holds 5 coins, the chest in the HALL 20, the guard 3, the CELLAR 7."""
    user = User(username="stacker", hashed_password="x", llm_settings={})
    db.add(user)
    await db.flush()
    adventure = AdventureTemplate(id=TEMPLATE, title="Stacks", owner_id=user.id, strict_rules=True)
    stack = coin_stack or {
        "quantity": 5,
        "max": 0,
        "places": [
            {"at": "CHEST", "quantity": 20},
            {"at": "GUARD", "quantity": 3},
            {"at": "CELLAR", "quantity": 7},
        ],
    }
    db.add_all(
        [
            adventure,
            WorldScene(id="HALL", template_id=TEMPLATE, label="Hall", description="Plain."),
            WorldScene(id="CELLAR", template_id=TEMPLATE, label="Cellar", description="Dark."),
            _object("COIN", "Coin", "HALL", metadata_json={"stack": stack, **COIN_HOOKS}),
            _object(
                "POTION",
                "Potion",
                "CELLAR",
                "CONSUMABLE",
                metadata_json={"stack": {"quantity": 2}, "hp_change": 1},
            ),
            _object("CHEST", "Chest", "HALL", "CONTAINER", inventory=[]),
            WorldEntity(
                id="GUARD",
                template_id=TEMPLATE,
                entity_type="NPC",
                name="Guard",
                description="A guard.",
                current_scene_id="HALL",
                hp=10,
                max_hp=10,
                metadata_json={
                    "on_receive_item_script": "tw.vars.set('paid', [received_item_ids[0], received_items[0]['quantity']])"
                },
            ),
        ]
    )
    adventure.original_manifest = {"scenes": [{"id": "HALL"}, {"id": "CELLAR"}]}
    adventure.character_presets = [{"id": "HERO", "name": "Ann", "hp": 20, "max_hp": 20}]
    adventure.character_selection = {"roster_version": 2, "default_hero_id": "HERO"}
    await db.commit()
    started = await start_session(db, adventure, user, "HERO")
    manager = GameTurnManager(db, started["game_id"], user)
    await manager.initialize()
    return manager


async def _rows(manager) -> dict[str, WorldEntity]:
    res = await manager.db.execute(
        select(WorldEntity).where(WorldEntity.session_id == manager.state.session_id)
    )
    return {row.id: row for row in res.scalars().all()}


def _carried(manager) -> dict[str, int]:
    states = manager.state.entity_states
    return {i["id"]: stack_quantity(i, states) for i in manager.avatar.inventory}


def _var(manager, name: str):
    return manager.state.entity_states.get("__script_vars__", {}).get(name)


async def _pile_in(manager, scene_id: str) -> tuple[str, int]:
    """(ID, quantity) of the one coin pile lying openly in a scene."""
    found = [
        (row.id, stack_quantity(row, manager.state.entity_states))
        for row in (await _rows(manager)).values()
        if row.name == "Coin" and row.current_scene_id == scene_id and not row.is_hidden
    ]
    held = {e["id"] for e in (await _rows(manager))["CHEST"].inventory or []}
    (pile,) = [p for p in found if p[0] not in held]
    return pile


async def _script(manager, code: str) -> list[str]:
    return [str(m) for m in await manager._execute_inline_script(code, "on_test", "COIN")]


async def _with_coins(db, amount: int) -> GameTurnManager:
    manager = await _seed(db)
    await _script(manager, f"tw.objects.add_quantity('COIN', {amount})")
    assert _carried(manager) == {"COIN": amount}
    return manager


async def _play(manager, event: GameEvent, message: str) -> list[str]:
    violations: list[str] = []
    async for _chunk in run_guardrail_chain(manager, event, message, violations):
        pass
    async for _chunk in apply_item_handovers(manager, event):
        pass
    await settle_and_notify(manager)
    await manager.db.flush()
    return violations


def test_stack_block_is_normalized():
    raw = {
        "quantity": "40",
        "max": 30,
        "places": [{"at": " CELLAR "}, {"at": "cellar", "quantity": 9}, {"at": ""}, "x"],
    }

    assert normalize_item_stack(raw) == {
        "quantity": 30,
        "max": 30,
        "places": [{"at": "CELLAR", "quantity": 1, "hidden": False}],
    }
    assert normalize_item_stack(None) is None


def test_equipment_cannot_stack():
    metadata = {"on_stack_added_text": "x"}

    store_item_stack(metadata, {"quantity": 5}, "WEAPON")

    assert metadata == {}


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("COIN*5", ("COIN", 5)),
        ("5 coins", ("coins", 5)),
        ("3x Coin", ("Coin", 3)),
        ("Coin", ("Coin", None)),
        ("Room 5", ("Room 5", None)),
    ],
)
def test_amounts_in_references(ref, expected):
    assert split_amount(ref) == expected


@pytest.mark.asyncio
async def test_session_start_spreads_the_item_over_its_places():
    async with TestSessionLocal() as db:
        manager = await _seed(db)
        rows = await _rows(manager)
        states = manager.state.entity_states

        assert await _pile_in(manager, "HALL") == ("COIN", 5)
        assert (await _pile_in(manager, "CELLAR"))[1] == 7
        (in_chest,) = rows["CHEST"].inventory
        (with_guard,) = rows["GUARD"].inventory
        assert stack_quantity(in_chest, states) == 20
        assert stack_quantity(with_guard, states) == 3
        assert states[in_chest["id"]]["cloned_from"] == "COIN"
        assert _var(manager, "added") is None


@pytest.mark.asyncio
async def test_picking_up_piles_fills_one_stack_under_the_base_id():
    async with TestSessionLocal() as db:
        manager = await _seed(db)
        pile, _quantity = await _pile_in(manager, "CELLAR")

        # The pile from the cellar first: COIN itself still lies in the hall.
        await _script(manager, f"tw.objects.to_player('{pile}')")

        assert _carried(manager) == {"COIN": 7}
        assert _var(manager, "added") == ["COIN", 7, 7]
        hall_id, in_hall = await _pile_in(manager, "HALL")
        assert hall_id != "COIN" and in_hall == 5

        await _script(manager, f"tw.objects.to_player('{hall_id}')")

        assert _carried(manager) == {"COIN": 12}
        assert _var(manager, "added") == ["COIN", 5, 12]


@pytest.mark.asyncio
async def test_surplus_over_the_limit_stays_here():
    async with TestSessionLocal() as db:
        manager = await _seed(db, {"quantity": 5, "max": 10, "places": []})

        messages = await _script(manager, "tw.objects.add_quantity('COIN', 14)")

        assert _carried(manager) == {"COIN": 10}
        assert any("You can only carry 10 Coin" in m for m in messages)
        assert (await _pile_in(manager, "HALL"))[1] == 9


@pytest.mark.asyncio
async def test_scripts_count_add_use_and_move_by_one_id():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 10)

        await _script(
            manager,
            "tw.vars.set('q', [tw.player.quantity('COIN'), tw.objects.quantity('COIN', 'GUARD'),"
            " tw.objects.quantity('COIN', 'CHEST'), tw.objects.quantity('COIN', 'CELLAR')])\n"
            "tw.vars.set('too_many', tw.objects.remove_quantity('COIN', 11))\n"
            "tw.vars.set('paid', tw.objects.move_quantity('COIN', 4, 'GUARD'))\n"
            "tw.vars.set('left', tw.player.quantity('COIN'))",
        )

        assert _var(manager, "q") == [10, 3, 20, 7]
        assert (_var(manager, "too_many"), _var(manager, "paid")) == (False, True)
        assert _var(manager, "left") == 6
        assert _carried(manager) == {"COIN": 6}
        assert _var(manager, "removed") == [4, 6, 10]
        (with_guard,) = (await _rows(manager))["GUARD"].inventory
        assert stack_quantity(with_guard, manager.state.entity_states) == 7


@pytest.mark.asyncio
async def test_used_up_stack_fires_empty_and_can_be_filled_again():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 2)

        messages = await _script(manager, "tw.objects.remove_quantity('COIN', 2)")

        assert _carried(manager) == {}
        assert "Your purse is empty." in messages
        await _script(manager, "tw.objects.add_quantity('COIN', 3)")
        assert _carried(manager) == {"COIN": 3}


@pytest.mark.asyncio
async def test_a_trigger_may_change_the_stack_itself():
    async with TestSessionLocal() as db:
        manager = await _seed(db)
        row = (await _rows(manager))["COIN"]
        row.metadata_json = {
            **row.metadata_json,
            "on_stack_added_script": "if quantity == 4:\n    tw.objects.add_quantity(item_id, 1)",
        }

        await _script(manager, "tw.objects.add_quantity('COIN', 4)")

        assert _carried(manager) == {"COIN": 5}


@pytest.mark.asyncio
async def test_commands_split_the_stack():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 20)
        handler = manager.interactions

        text, _events = await drop_inventory_items(handler, "Coin*4", multi=False)
        assert "4x Coin" in text
        await settle_and_notify(manager)
        assert _carried(manager) == {"COIN": 16}
        assert (await _pile_in(manager, "HALL"))[1] == 9

        command = await typed_give_command(manager, "give 6 coin to Guard")
        assert command is not None
        outcome = await give_items_to_npc(manager, command.removeprefix("/give_items "))
        await settle_and_notify(manager)
        assert outcome.events[0][1] == "You give 6x Coin to Guard."
        assert _var(manager, "paid") == ["COIN", 6]
        assert _carried(manager) == {"COIN": 10}

        events = await put_items_into_container(handler, "CHEST | COIN*11")
        assert events == [("system", "You only have 10x Coin.")]
        await put_items_into_container(handler, "CHEST | COIN")
        await settle_and_notify(manager)
        assert _carried(manager) == {}
        (in_chest,) = (await _rows(manager))["CHEST"].inventory
        assert stack_quantity(in_chest, manager.state.entity_states) == 30


@pytest.mark.asyncio
async def test_game_master_amounts_are_counted_by_the_engine():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 20)

        paid = GameEvent(
            removed_inventory_item_ids=["COIN"], stack_amounts=[{"item_id": "COIN", "amount": 10}]
        )
        assert await _play(manager, paid, "I throw ten coin into the well") == []
        assert _carried(manager) == {"COIN": 10}
        assert paid.used_stacks == {"COIN": 10}

        handed = GameEvent(
            given_items=[{"item_id": "COIN", "npc_id": "GUARD"}],
            stack_amounts=[{"item_id": "COIN", "amount": 4}],
        )
        assert await _play(manager, handed, "/say Four coin for you, guard") == []
        assert _carried(manager) == {"COIN": 6}
        assert _var(manager, "paid") == ["COIN", 4]

        # No amount: one of them.
        await _play(manager, GameEvent(removed_inventory_item_ids=["COIN"]), "I flip a coin away")
        assert _carried(manager) == {"COIN": 5}


@pytest.mark.asyncio
async def test_game_master_cannot_spend_more_than_there_is():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 3)
        event = GameEvent(
            removed_inventory_item_ids=["COIN"], stack_amounts=[{"item_id": "COIN", "amount": 50}]
        )

        assert await _play(manager, event, "I pay 50 coin") == ["You only carry 3x Coin."]

        assert _carried(manager) == {"COIN": 3}


@pytest.mark.asyncio
async def test_game_master_picks_up_and_drops_a_part():
    async with TestSessionLocal() as db:
        manager = await _seed(db)
        coin = {"id": "COIN", "name": "Coin"}
        amount = [{"item_id": "COIN", "amount": 2}]

        taken = GameEvent(new_inventory_items=[coin], stack_amounts=amount)
        await _play(manager, taken, "I take two coin")

        assert _carried(manager) == {"COIN": 2}
        assert (await _pile_in(manager, "HALL"))[1] == 3

        dropped = GameEvent(
            removed_inventory_item_ids=["COIN"],
            spawned_items=[coin],
            stack_amounts=[{"item_id": "COIN", "amount": 1}],
        )
        await _play(manager, dropped, "I drop a coin")

        assert _carried(manager) == {"COIN": 1}
        assert (await _pile_in(manager, "HALL"))[1] == 4


@pytest.mark.asyncio
async def test_consuming_takes_one_off_the_stack():
    async with TestSessionLocal() as db:
        manager = await _seed(db)
        await _script(manager, "tw.objects.to_player('POTION')")

        await execute_protagonist_consume(manager, "Potion")
        assert _carried(manager) == {"POTION": 1}
        await execute_protagonist_consume(manager, "Potion")
        await settle_and_notify(manager)
        assert _carried(manager) == {}


@pytest.mark.asyncio
async def test_sheet_scene_and_prompt_show_the_quantity():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 10)

        sheet = await AdventureLogic.build_sheet_snapshot(manager.avatar, manager.state, db)
        entities = {
            e["id"]: e for e in await AdventureLogic.build_session_entities(db, manager.state)
        }
        prompt = MemoryManager._project_inventory_item(
            manager.avatar.inventory[0], manager.state.entity_states
        )

        (carried,) = [i for i in sheet["inventory"] if i["id"] == "COIN"]
        assert carried["stack"] == {"quantity": 10, "max": 0, "base_id": "COIN"}
        assert entities["CHEST"]["inventory"][0]["stack"]["quantity"] == 20
        pile_id, _quantity = await _pile_in(manager, "HALL")
        assert entities[pile_id]["stack"] == {"quantity": 5, "max": 0, "base_id": "COIN"}
        assert prompt["quantity"] == 10
        assert (await db.execute(select(ChatMessage.id).limit(1))).first()


@pytest.mark.asyncio
async def test_npc_uses_one_piece_of_a_stack():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 1)
        await _script(manager, "tw.objects.move_quantity('POTION', 2, 'GUARD', 'CELLAR')")
        await _script(
            manager,
            "tw.npcs.get('GUARD').consume('POTION')\n"
            "tw.vars.set('left', tw.objects.quantity('POTION', 'GUARD'))",
        )
        assert _var(manager, "left") == 1


@pytest.mark.asyncio
async def test_loot_entries_carry_their_quantity():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 1)
        loot = await manager.combat._normalize_loot_items(["COIN__GUARD"])
        assert loot[0]["stack"]["quantity"] == 3
        assert loot[0]["stack"]["base_id"] == "COIN"


@pytest.mark.asyncio
async def test_companion_takes_and_returns_a_part_of_the_stack():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 10)
        guard = (await _rows(manager))["GUARD"]
        guard.metadata_json = {"companion": {"recruitable": True}}
        await db.commit()
        await _script(manager, "tw.party.recruit('GUARD')")
        await transfer_companion_items(manager, GIVE, "COIN*4")
        assert _carried(manager) == {"COIN": 6}
        events = await transfer_companion_items(manager, TAKE, "COIN*2")
        assert _carried(manager) == {"COIN": 8}, events
        refused = await transfer_companion_items(manager, TAKE, "COIN*50")
        assert refused == [("system", "There are only 5x Coin.")]


@pytest.mark.asyncio
async def test_a_region_built_later_brings_only_its_own_share():
    async with TestSessionLocal() as db:
        manager = await _with_coins(db, 5)
        coin = await _template_coin(db)
        places = [*coin.metadata_json["stack"]["places"], {"at": "ATTIC", "quantity": 9}]
        coin.metadata_json = {**coin.metadata_json, "stack": {"quantity": 5, "places": places}}
        before = set(await _rows(manager))
        await place_item_stacks(db, manager.state, [coin], {"ATTIC"}, only_at={"ATTIC"})
        new = set(await _rows(manager)) - before
        assert new == {"COIN__ATTIC"}
        assert manager.state.entity_states["COIN__ATTIC"]["quantity"] == 9


async def _template_coin(db) -> WorldEntity:
    query = select(WorldEntity).where(WorldEntity.template_id == TEMPLATE, WorldEntity.id == "COIN")
    return (await db.execute(query)).scalars().one()
