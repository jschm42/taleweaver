"""New scenes, exits and quests proposed by the editor assistant."""

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing.ai_fix_sanitize import sanitize_proposals
from backend.engine.world.sections import ensure_sections
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from tests.conftest import TestSessionLocal
from tests.test_editor_assistant import _seed_user_with_adventure
from tests.test_editor_assistant_changes import (
    USER,
    _apply,
    _patch,
    _proposal,
    _state,
    _undo,
    client,
)

__all__ = ["client"]

SUMMARY = {
    "scenes": [{"id": "LOBBY", "section_id": "TOWER"}, {"id": "YARD", "section_id": "MAIN"}],
    "exits": [{"from_scene_id": "LOBBY", "to_scene_id": "YARD", "exit_type": "one_way"}],
    "npcs": [{"id": "MIRA"}],
    "objects": [{"id": "KEY", "item_type": "DEFAULT"}],
    "quests": [{"id": "FIND_KEY"}],
    "sequences": [{"id": "ACT_1"}],
    "sections": [
        {"id": "MAIN", "status": "built"},
        {"id": "TOWER", "status": "built"},
        {"id": "HARBOR", "status": "stub"},
    ],
}
FLAT = _patch("new_scene", "FLAT", label="Flat", description="A small flat.")
STAIRS = _patch("new_exit", "LOBBY->FLAT", label="a narrow staircase")
QUEST = {"title": "Rent", "description": "Pay the rent.", "goal": "The rent is paid."}


def _sanitize(*patches: dict, allow_create: bool = True):
    return sanitize_proposals([_proposal(*patches)], SUMMARY, allow_create=allow_create)


# --- checks ---


def test_a_home_is_ordered_and_joins_the_region_of_its_neighbour():
    # Arrange: the model names the character and the exit before the scene exists
    move = _patch("npc", "MIRA", current_scene_id="FLAT")

    # Act
    result = _sanitize(move, STAIRS, FLAT)

    # Assert
    patches = result.proposals[0].patches
    assert [p.target_type for p in patches] == ["new_scene", "new_exit", "npc"]
    assert patches[0].field_updates["section_id"] == "TOWER"
    assert patches[1].field_updates["exit_type"] == "bidirectional"


def test_an_exit_may_name_its_scenes_as_fields():
    # Act
    result = _sanitize(
        _patch("new_exit", "BACK_DOOR", from_scene_id="yard", to_scene_id="lobby", label="a door")
    )

    # Assert
    patch = result.proposals[0].patches[0]
    assert patch.target_id == "YARD->LOBBY"
    assert "from_scene_id" not in patch.field_updates


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        (_patch("new_scene", "LOBBY", label="L", description="D"), "already exists"),
        (_patch("new_scene", "MIRA", label="L", description="D"), "already exists"),
        (_patch("new_scene", "DYN_X", label="L", description="D"), "reserved"),
        (_patch("new_scene", "FLAT", label="L"), "new_scene.description is missing"),
        (
            _patch("new_scene", "FLAT", label="L", description="D", section_id="HARBOR"),
            "region 'HARBOR' is planned",
        ),
        (_patch("new_exit", "LOBBY->NOWHERE", label="L"), "'NOWHERE' does not exist"),
        (_patch("new_exit", "LOBBY->YARD", label="L"), "already exists"),
        (_patch("new_exit", "LOBBY->LOBBY", label="L"), "FROM_SCENE_ID->TO_SCENE_ID"),
        (_patch("new_exit", "YARD->LOBBY", label="L" * 101), "label is too long"),
        (_patch("new_exit", "YARD->LOBBY", label="L", exit_type="portal"), "exit_type portal"),
        (
            _patch("new_exit", "YARD->LOBBY", label="L", item_to_unlock="KEY"),
            "lock_description is missing",
        ),
        (_patch("new_quest", "FIND_KEY", **QUEST), "already exists"),
        (_patch("new_quest", "RENT", **QUEST, required_item_id="COIN"), "'COIN' does not exist"),
        (_patch("new_quest", "RENT", **QUEST, guard_expression="tw.("), "invalid syntax"),
    ],
)
def test_creations_that_cannot_work_are_refused(patch, reason):
    # Act
    result = _sanitize(patch)

    # Assert
    assert not result.proposals
    assert reason in ", ".join(result.rejected)


def test_each_proposal_knows_only_its_own_creations():
    # Act: the second alternative uses the scene of the first one
    result = sanitize_proposals(
        [_proposal(FLAT, STAIRS), _proposal(STAIRS)], SUMMARY, allow_create=True
    )

    # Assert
    assert len(result.proposals) == 1
    assert "new_exit scene 'FLAT' does not exist" in result.rejected


def test_the_validator_fix_still_cannot_create():
    # Act / Assert
    assert not _sanitize(FLAT, STAIRS, allow_create=False).proposals


# --- applying ---

HOME = (
    _patch("new_scene", "FLAT", label="Flat", description="A small flat."),
    _patch(
        "new_exit",
        "START->FLAT",
        label="a narrow staircase",
        exit_type="bidirectional",
        item_to_unlock="FLAT_KEY",
        lock_description="Locked.",
    ),
    _patch("npc", "OLD_LIBRARIAN", current_scene_id="FLAT"),
)
FLAT_KEY = _patch(
    "new_object", "FLAT_KEY", name="Key", description="A key.", current_scene_id="START"
)


async def _seed_with_region() -> str:
    tpl_id = await _seed_user_with_adventure(USER)
    async with TestSessionLocal() as db:
        adventure = await db.get(AdventureTemplate, tpl_id)
        adventure.world_sections = ensure_sections([], adventure.title)
        for scene in (await db.execute(select(WorldScene))).scalars():
            scene.section_id = adventure.world_sections[0]["id"]
        await db.commit()
    return tpl_id


async def test_a_home_with_its_way_there_is_created_and_undone(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_with_region()
    before = await _state(tpl_id)

    # Act
    applied = (await _apply(client, tpl_id, HOME[0], FLAT_KEY, *HOME[1:])).json()

    # Assert
    assert applied["status"] == "applied", applied
    assert applied["new_findings"] == []
    async with TestSessionLocal() as db:
        scene = (await db.execute(select(WorldScene).where(WorldScene.id == "FLAT"))).scalar_one()
        door = (
            await db.execute(select(WorldExit).where(WorldExit.to_scene_id == "FLAT"))
        ).scalar_one()
        npc = (
            await db.execute(select(WorldEntity).where(WorldEntity.id == "OLD_LIBRARIAN"))
        ).scalar_one()
    assert scene.section_id
    assert (door.from_scene_id, door.is_locked, door.item_to_unlock) == ("START", True, "FLAT_KEY")
    assert npc.current_scene_id == "FLAT"

    undone = await _undo(client, tpl_id, applied["change_id"])
    assert undone.status_code == 200, undone.text
    after = await _state(tpl_id)
    assert after.keys() == before.keys()
    assert after["entity:OLD_LIBRARIAN"] == before["entity:OLD_LIBRARIAN"]


async def test_a_failing_patch_leaves_nothing_behind(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    before = await _state(tpl_id)

    # Act: the exit leads to a scene that does not exist
    resp = await _apply(client, tpl_id, HOME[0], _patch("new_exit", "FLAT->NOWHERE", label="door"))

    # Assert
    assert 400 <= resp.status_code < 500
    assert await _state(tpl_id) == before


async def test_a_value_of_the_wrong_type_is_a_bad_request(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)

    # Act
    resp = await _apply(client, tpl_id, _patch("new_quest", "RENT", **QUEST, exp_reward="lots"))

    # Assert
    assert resp.status_code == 400
    assert "new_quest" in resp.json()["detail"]


async def test_a_scene_without_a_way_in_is_reported(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)

    # Act: the author left the exit out
    applied = (await _apply(client, tpl_id, HOME[0])).json()

    # Assert
    assert any("FLAT" in str(f["location"]) for f in applied["new_findings"]), applied


async def test_undo_keeps_a_new_scene_that_is_in_use(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    applied = (await _apply(client, tpl_id, *HOME[:1])).json()
    await _apply(client, tpl_id, _patch("npc", "OLD_LIBRARIAN", current_scene_id="FLAT"))

    # Act
    resp = await _undo(client, tpl_id, applied["change_id"])

    # Assert
    assert resp.status_code == 409
    assert "OLD_LIBRARIAN" in resp.json()["detail"]
    assert "scene:FLAT" in await _state(tpl_id)


async def test_a_quest_keeps_its_rule(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    patch = _patch("new_quest", "RENT", **QUEST, exp_reward=50, required_item_id="SAFE_01")

    # Act
    applied = (await _apply(client, tpl_id, patch)).json()

    # Assert
    assert applied["applied_targets"] == ["new_quest:RENT"]
    async with TestSessionLocal() as db:
        quest = (await db.get(AdventureTemplate, tpl_id)).quests[0]
    assert (quest["title"], quest["exp_reward"], quest["required_item_id"]) == (
        "Rent",
        50,
        "SAFE_01",
    )
    assert "guard_expression" not in quest
