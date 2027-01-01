"""Tests for spawning, despawning and respawning NPCs (tw.npcs.spawn & co., docs/specs/npc_pool.md)."""

from copy import deepcopy

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.core.world_validator import validate_adventure
from backend.engine.blueprint import analyze_blueprint
from backend.engine.manifest_apply.npcs import npc_metadata
from backend.engine.rules.npc_pool import (
    AWAY_SCENE_ID,
    NPC_POOL_STATE_KEY,
    apply_npc_pool_ops,
    read_npc_pool,
)
from backend.engine.rules.pool_npc import is_pool_npc, store_pool_flag
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.turn.npc_pool_flow import prepare_npc_pool, settle_npc_pool
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.world.world_schemas import WorldNPCSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

SESSION_ID = "session-pool"
HOURGLASS = {"time_system": "custom_units", "time_config": {"ticks_per_unit": 60}}


def _wolf(**extra) -> dict:
    return {"id": "WOLF", "name": "Wolf", "entity_type": "NPC", "current_scene_id": "ROAD",
            "hp": 20, "max_hp": 20, "is_hidden": False, "inventory": [], **extra}  # fmt: skip


def _run(code: str, entities: dict, now: int = 0, pool=None, clock=None) -> GameContext:
    view = {"elapsed_ticks": now, "minutes": now, "clock": {}, **(clock or {})}
    context = GameContext(
        current_scene_id="ROAD", entities=entities, in_game_time=now, clock=view, npc_pool=pool
    )
    ScriptRunner([]).execute_code(code, {"tw": context, "game": context})
    return context


def _result(context: GameContext):
    return context.changeset.var_updates["r"]


# --- Script API -------------------------------------------------------------------------


def test_spawn_respects_limit_and_returns_a_visible_copy():
    # Act
    context = _run(
        "ids = []\n"
        "for i in range(4):\n"
        "    npc = tw.npcs.spawn('WOLF', position='by the ford', limit=2)\n"
        "    ids.append(npc.id if npc else None)\n"
        "tw.vars.set('r', [ids, len(tw.npcs.spawned('WOLF_1'))])",
        {"WOLF": _wolf(is_hidden=True, is_defeated=True, current_scene_id="DEN")},
    )

    # Assert
    assert _result(context) == [["WOLF_1", "WOLF_2", None, None], 2]
    copy = context.npcs.get("WOLF_1")
    assert (copy.current_scene_id, copy.is_hidden, copy.hp) == ("ROAD", False, 20)
    assert copy.get_attribute("spatial_position") == "by the ford"


@pytest.mark.parametrize(
    ("now", "cooldown", "clock", "spawned"),
    [
        (1000, "1d", None, False),
        (1540, "1d", None, True),
        (159, "1u", HOURGLASS, False),
        (160, "1u", HOURGLASS, True),
    ],
)
def test_spawn_cooldown_counts_in_every_time_system(now, cooldown, clock, spawned):
    # Act
    context = _run(
        f"tw.vars.set('r', tw.npcs.spawn('WOLF', cooldown='{cooldown}') is not None)",
        {"WOLF": _wolf()},
        now=now,
        pool={"spawned_at": {"WOLF": 100}},
        clock=clock,
    )

    # Assert
    assert _result(context) is spawned


def test_despawned_copy_is_reused_by_the_next_spawn():
    # Act
    context = _run(
        "first = tw.npcs.spawn('WOLF')\n"
        "first.despawn()\n"
        "gone = first.is_despawned\n"
        "second = tw.npcs.spawn('WOLF')\n"
        "tw.vars.set('r', [gone, second.id, second.is_despawned, second.is_hidden])",
        {"WOLF": _wolf()},
    )

    # Assert
    assert _result(context) == [True, "WOLF_1", False, False]
    assert len(context.changeset.cloned_entities) == 1


def test_respawn_waits_from_the_defeat_on():
    # Arrange
    defeated = {"WOLF": _wolf(hp=0, is_defeated=True)}
    pool = {"down": {"WOLF": {"at": 100, "scene_id": "ROAD"}}}
    code = "tw.vars.set('r', tw.npcs.respawn('WOLF', after='2h'))"

    # Act
    early = _run(code, defeated, now=150, pool=pool)
    late = _run(code, defeated, now=220, pool=pool)

    # Assert
    assert _result(early) is False
    assert early.npcs.pool_data()["pending"]["WOLF"]["due"] == 220
    assert _result(late) is True
    wolf = late.npcs.get("WOLF")
    assert (wolf.hp, wolf.is_defeated, wolf.current_scene_id) == (20, False, "ROAD")
    assert wolf.down_for is None


@pytest.mark.parametrize("call", ["respawn('WOLF')", "respawn('NOBODY')", "cancel_respawn('WOLF')"])
def test_nothing_happens_without_an_npc_that_is_down(call):
    # Act
    context = _run(f"tw.vars.set('r', tw.npcs.{call})", {"WOLF": _wolf()})

    # Assert
    assert _result(context) is False
    assert context.changeset.npc_pool_ops == []


def test_unreadable_time_span_changes_nothing():
    # Act
    context = _run(
        "tw.vars.set('r', tw.npcs.respawn('WOLF', after='soon'))",
        {"WOLF": _wolf(hp=0, is_defeated=True)},
    )

    # Assert
    assert _result(context) is False
    assert context.npcs.pool_data()["pending"] == {}


def test_a_reused_copy_starts_without_the_memories_of_the_last_one():
    # Arrange
    states = {
        "WOLF_1": {"hp": 0, "is_defeated": True, "is_attackable": False, "name": "Wolf"},
        "__npc_memory__": {"WOLF_1": [{"key": "a", "text": "b"}], "PIP": []},
        "__routines__": {"scene": "ROAD", "npcs": {"WOLF_1": {"key": "1"}, "PIP": {"key": "2"}}},
    }

    # Act
    apply_npc_pool_ops(states, [{"op": "back", "npc_id": "WOLF_1", "as_new": True}])

    # Assert
    assert states["WOLF_1"] == {"name": "Wolf"}
    assert states["__npc_memory__"] == {"PIP": []}
    assert states["__routines__"] == {"scene": "ROAD", "npcs": {"PIP": {"key": "2"}}}


# --- Session ----------------------------------------------------------------------------


async def _manager(db, entity_states: dict, scene_id: str = "ROAD") -> GameTurnManager:
    user = User(username="pool_tester", hashed_password="pw", role="user")
    adv = AdventureTemplate(id="adv-pool", title="Road", owner_id="admin", time_per_turn=10,
                            strict_rules=True, rule_enforcement_mode="rpg",
                            clock_enabled=True)  # fmt: skip
    db.add_all([user, adv])
    await db.flush()
    avatar = Avatar(id="av-pool", template_id=adv.id, user_id=user.id, name="Hero", role="Bard",
                    hp=100, max_hp=100, mana=50, max_mana=50, stamina=100, max_stamina=100,
                    stats={}, inventory=[], equipment={})  # fmt: skip
    state = SessionState(session_id=SESSION_ID, template_id=adv.id, avatar_id=avatar.id,
                         user_id=user.id, current_scene_id=scene_id, in_game_time=0,
                         entity_states=entity_states)  # fmt: skip
    scenes = [
        WorldScene(id=s, session_id=SESSION_ID, label=s, description=s) for s in ("ROAD", "INN")
    ]
    wolf = WorldEntity(id="WOLF", session_id=SESSION_ID, entity_type="NPC", name="Wolf",
                       description="A wolf.", current_scene_id="ROAD", hp=0, max_hp=20,
                       is_hidden=False, is_in_inventory=False, inventory=[],
                       metadata_json={"is_defeated": True})  # fmt: skip
    db.add_all([avatar, state, *scenes, wolf])
    await db.commit()
    manager = GameTurnManager(db, SESSION_ID, user)
    await manager.initialize()
    return manager


def _defeated() -> dict:
    return {"WOLF": {"hp": 0, "is_defeated": True, "is_attackable": False}}


@pytest.mark.asyncio
async def test_scheduled_respawn_waits_until_the_player_has_left(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, _defeated())
        await prepare_npc_pool(manager)
        await manager._execute_inline_script(
            "tw.npcs.respawn('WOLF', after='1h')", "on_defeat", "WOLF"
        )

        # Act
        manager.state.in_game_time = 60
        await settle_npc_pool(manager)
        notes_at_the_body = await prepare_npc_pool(manager)
        still_down = manager.state.entity_states["WOLF"]["is_defeated"]
        manager.state.current_scene_id = "INN"
        await settle_npc_pool(manager)

        # Assert
        assert (notes_at_the_body, still_down) == ([], True)
        entry = manager.state.entity_states["WOLF"]
        assert (entry["hp"], entry["is_defeated"], entry["current_scene_id"]) == (20, False, "ROAD")
        assert "is_attackable" not in entry
        pool = read_npc_pool(manager.state.entity_states)
        assert (pool["down"], pool["pending"]) == ({}, {})


@pytest.mark.asyncio
async def test_return_into_the_players_scene_is_announced_before_the_narration(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, _defeated())
        await manager._execute_inline_script(
            "tw.npcs.despawn('WOLF')\ntw.npcs.respawn('WOLF', 'ROAD', after='30m')", "t", "WOLF"
        )
        row = (await db.execute(select(WorldEntity).where(WorldEntity.id == "WOLF"))).scalar_one()
        away = (row.current_scene_id, row.is_hidden)
        await prepare_npc_pool(manager)

        # Act
        manager.state.in_game_time = 30
        await settle_npc_pool(manager)
        settled = row.current_scene_id
        notes = await prepare_npc_pool(manager)

        # Assert
        assert away == (AWAY_SCENE_ID, True)
        assert settled == AWAY_SCENE_ID
        assert notes == ["Wolf appears in this scene now."]
        assert (row.current_scene_id, row.is_hidden, row.hp) == ("ROAD", False, 20)


@pytest.mark.asyncio
async def test_defeat_time_is_noted_without_any_script(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, _defeated())
        manager.state.in_game_time = 40

        # Act
        await settle_npc_pool(manager)
        manager.state.in_game_time = 90
        await settle_npc_pool(manager)

        # Assert
        assert manager.state.entity_states[NPC_POOL_STATE_KEY]["down"]["WOLF"]["at"] == 40


@pytest.mark.asyncio
async def test_copy_of_a_defeated_npc_is_ready_to_fight(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, _defeated())

        # Act
        await manager._execute_inline_script("tw.npcs.spawn('WOLF', 'INN')", "t", "WOLF")

        # Assert
        row = (await db.execute(select(WorldEntity).where(WorldEntity.id == "WOLF_1"))).scalar_one()
        assert (row.current_scene_id, row.hp, row.metadata_json) == ("INN", 20, {})


@pytest.mark.asyncio
@pytest.mark.parametrize(("is_pool", "original_scene"), [(False, "INN"), (True, AWAY_SCENE_ID)])
async def test_init_script_can_populate_the_world(client, setup_test_db, is_pool, original_scene):
    # Arrange
    metadata = {"is_template": is_pool, "companion": {"starts_in_party": True}} if is_pool else {}
    async with TestSessionLocal() as db:
        user = User(username="pooler", hashed_password="x", role="admin")
        db.add(user)
        await db.flush()
        script = "for i in range(2):\n    tw.npcs.spawn('WOLF', 'ROAD', 'the ditch')\n"
        template = AdventureTemplate(
            title="Pool", owner_id=user.id, version="2.0.0", is_ready=True, creation_status="Ready",
            original_manifest={"version": "2.0.0", "start_scene_id": "INN", "init_script": script},
        )  # fmt: skip
        db.add(template)
        await db.flush()
        for scene_id in ("INN", "ROAD"):
            db.add(
                WorldScene(id=scene_id, template_id=template.id, label=scene_id, description="-")
            )
        db.add(WorldEntity(id="WOLF", template_id=template.id, entity_type="NPC", name="Wolf",
                           description="A wolf.", current_scene_id="INN", hp=20, max_hp=20,
                           is_hidden=not is_pool, metadata_json=metadata))  # fmt: skip
        db.add(Avatar(user_id=user.id, template_id=template.id, name="Hero", inventory=[]))
        await db.commit()
        template_id = template.id

    # Act
    start = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        headers={"Authorization": f"Bearer {create_access_token(data={'sub': 'pooler'})}"},
    )

    # Assert
    async with TestSessionLocal() as db:
        query = select(WorldEntity).where(WorldEntity.session_id == start.json()["game_id"])
        rows = {row.id: row for row in (await db.execute(query)).scalars().all()}
        state = (await db.execute(select(SessionState))).scalar_one()
    assert sorted(rows) == ["WOLF", "WOLF_1", "WOLF_2"]
    original, copy = rows["WOLF"], rows["WOLF_2"]
    assert (original.current_scene_id, original.is_hidden) == (original_scene, True)
    assert not is_pool_npc(copy.metadata_json)
    assert "WOLF" not in (state.entity_states.get("__party__") or {}).get("recruited", [])
    assert (copy.current_scene_id, copy.spatial_position, copy.is_hidden) == (
        "ROAD", "the ditch", False,
    )  # fmt: skip
    assert "__init_clones__" not in state.entity_states


# --- Pool NPCs (is_template) ---------------------------------------------------------------

POOL_WOLF = _wolf(metadata_json={"is_template": True, "combat_group": "PACK"}, is_hidden=True,
                  current_scene_id=AWAY_SCENE_ID)  # fmt: skip


@pytest.mark.parametrize("call", ["spawn('WOLF')", "clone('WOLF')"])
def test_copy_of_a_pool_npc_is_a_character_of_its_own(call):
    context = _run(f"npc = tw.npcs.{call}\ntw.vars.set('r', npc.id)", {"WOLF": deepcopy(POOL_WOLF)})

    # Assert: visible, with the player, and no template any more
    copy = context.npcs._entities[_result(context)]
    assert (copy["current_scene_id"], copy["is_hidden"]) == ("ROAD", False)
    assert copy["metadata_json"] == {"combat_group": "PACK"}


def test_pool_npc_itself_cannot_be_respawned():
    context = _run("tw.vars.set('r', tw.npcs.respawn('WOLF'))", {"WOLF": deepcopy(POOL_WOLF)})

    assert _result(context) is False
    assert not context.changeset.npc_pool_ops


def test_pool_flag_survives_blueprint_manifest_and_editor():
    # Blueprint -> manifest -> stored metadata -> editor save
    blueprint, _ = analyze_blueprint(
        "[Scene: ROAD] Road\nDark.\n[NPC: WOLF] Wolf\nin: ROAD\npool: yes\n"
    )
    npc = next(b for b in blueprint.blocks if b.kind == "npc")
    assert npc.fields["is_template"].value is True
    assert npc_metadata({"id": "WOLF", "is_template": True})["is_template"] is True
    assert "is_template" not in npc_metadata({"id": "WOLF", "is_template": False})
    assert "is_template" in WorldNPCSchema.model_fields

    metadata = {"is_template": True, "goal": "x"}
    store_pool_flag(metadata, None)
    assert metadata["is_template"] is True
    store_pool_flag(metadata, False)
    assert metadata == {"goal": "x"}


def _codes(**payload) -> list[str]:
    data = {"adventure": {}, "scenes": [{"id": "ROAD"}], "npcs": [{**POOL_WOLF, "npc_type": "ANIMAL",
            "current_scene_id": "ROAD"}], **payload}  # fmt: skip
    return [f.code for f in validate_adventure(data)]


def test_validator_finds_unused_and_expected_pool_npcs():
    spawning = [{"id": "s", "trigger": "on_enter_scene", "code": "tw.npcs.spawn('WOLF')"}]

    assert "pool_npc_never_spawned" in _codes()
    clean = _codes(scripts=spawning)
    assert not {"pool_npc_never_spawned", "pool_npc_expected", "combat_group_single_member"} & set(
        clean
    )
    hunt = [{"id": "HUNT", "required_defeated_npc_id": "WOLF"}]
    assert "pool_npc_expected" in _codes(quests=hunt, scripts=spawning)
