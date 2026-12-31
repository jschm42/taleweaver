"""Before/after values, undo and deletions of the editor assistant."""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.engine.adventures.json_changes import (
    RevertConflictError,
    json_changes,
    revert_changes,
)
from backend.engine.adventures.template_state import read_template_state
from backend.main import app
from backend.models.adventure_template import AdventureTemplate
from backend.models.editor_change import EditorChange
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from tests.conftest import TestSessionLocal
from tests.test_ai_fix_endpoint import _auth_headers
from tests.test_editor_assistant import _patch_llm, _seed_user_with_adventure

USER = "assistant_undo"


@pytest.fixture
async def client():
    from backend.core.database import get_db
    from tests.conftest import override_get_db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


def _patch(target_type: str, target_id: str | None, **updates) -> dict:
    return {
        "target_type": target_type,
        "target_id": target_id,
        "description": "Change it.",
        "field_updates": updates,
    }


def _proposal(*patches: dict) -> dict:
    return {"title": "Change", "summary": "Changes something.", "patches": list(patches)}


async def _apply(client, tpl_id: str, *patches: dict):
    return await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/apply",
        headers=_auth_headers(USER),
        json={"proposal": _proposal(*patches)},
    )


async def _undo(client, tpl_id: str, change_id: str):
    return await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/changes/{change_id}/undo",
        headers=_auth_headers(USER),
    )


async def _state(tpl_id: str) -> dict:
    async with TestSessionLocal() as db:
        return await read_template_state(db, tpl_id)


# --- pure change records ---


def test_changes_name_only_what_changed_and_can_be_reverted():
    # Arrange
    before = {"a": {"list": [{"id": "1", "t": "x"}, {"id": "2"}, {"id": "3"}], "gone": 1}}
    after = {"a": {"list": [{"id": "1", "t": "y"}, {"id": "3"}, {"id": "4"}], "new": [1]}}

    # Act
    changes = json_changes(before, after)

    # Assert
    assert {"path": ["a", "list", {"id": "1"}, "t"], "before": "x", "after": "y"} in changes
    assert revert_changes(after, changes) == before


def test_revert_leaves_later_changes_elsewhere_alone():
    # Arrange
    before = {"seq": [{"id": "A", "title": "1"}, {"id": "B", "title": "1"}]}
    after = {"seq": [{"id": "A", "title": "2"}, {"id": "B", "title": "1"}]}
    later = {"seq": [{"id": "A", "title": "2"}, {"id": "B", "title": "mine"}]}

    # Act
    result = revert_changes(later, json_changes(before, after))

    # Assert
    assert result == {"seq": [{"id": "A", "title": "1"}, {"id": "B", "title": "mine"}]}


def test_revert_refuses_a_value_that_changed_again():
    # Arrange
    changes = json_changes({"a": {"t": 1}}, {"a": {"t": 2}})

    # Act / Assert
    with pytest.raises(RevertConflictError, match="a / t"):
        revert_changes({"a": {"t": 3}}, changes)


# --- cards ---


async def test_proposals_carry_the_stored_values(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    async with TestSessionLocal() as db:
        npc = (
            await db.execute(select(WorldEntity).where(WorldEntity.id == "OLD_LIBRARIAN"))
        ).scalar_one()
        npc.metadata_json = {"on_interact_script": "tw.story.narrate('Hush.')"}
        exit_id = (await db.execute(select(WorldExit.id))).scalar_one()
        await db.commit()
    patches = [
        _patch(
            "npc",
            "OLD_LIBRARIAN",
            description="A cheerful keeper.",
            goal="Sleep",
        ),
        _patch("npc", "OLD_LIBRARIAN", on_interact_script="tw.story.narrate('Hello!')"),
        _patch("exit", exit_id, locked=False),
    ]
    _patch_llm(monkeypatch, {"answer": "Here.", "proposals": [_proposal(*patches)]}, {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers(USER),
        json={"message": "Cheer the librarian up."},
    )

    # Assert
    npc_patch, exit_patch = resp.json()["proposals"][0]["patches"]
    assert npc_patch["target_name"] == "Old Librarian"
    assert npc_patch["previous"] == {
        "description": "A wizened keeper.",
        "goal": None,
        "on_interact_script": "tw.story.narrate('Hush.')",
    }
    assert exit_patch["previous"] == {"locked": True}


async def test_a_deletion_lists_its_uses_and_stands_alone(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    async with TestSessionLocal() as db:
        adv = await db.get(AdventureTemplate, tpl_id)
        adv.quests = [{"id": "Q1", "name": "Ask OLD_LIBRARIAN", "description": "d"}]
        await db.commit()
    delete = _patch("delete_npc", "old_librarian")
    mixed = _proposal(delete, _patch("scene", "START", label="Hall"))
    unknown = _proposal(_patch("delete_npc", "NOBODY"))
    wrapper = {"answer": "Sure.", "proposals": [_proposal(delete), mixed, unknown]}
    _patch_llm(monkeypatch, wrapper, {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers(USER),
        json={"message": "Delete the librarian."},
    )

    # Assert
    proposals = resp.json()["proposals"]
    assert len(proposals) == 1
    patch = proposals[0]["patches"][0]
    assert patch["target_id"] == "OLD_LIBRARIAN"
    assert len(patch["used_by"]) == 1 and "quest:Q1" in patch["used_by"][0]


# --- apply and undo ---


async def test_undo_restores_every_row(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    before = await _state(tpl_id)

    # Act
    applied = await _apply(
        client,
        tpl_id,
        _patch("npc", "OLD_LIBRARIAN", goal="Sleep", on_interact_text="Zzz."),
        _patch("scene", "START", label="Hall"),
        _patch("adventure", None, title="New title"),
        _patch("new_npc", "CAT", name="Cat", description="A cat.", current_scene_id="START"),
    )
    changed = await _state(tpl_id)
    undone = await _undo(client, tpl_id, applied.json()["change_id"])

    # Assert
    assert applied.json()["status"] == "applied", applied.text
    assert changed != before and "entity:CAT" in changed
    assert undone.status_code == 200, undone.text
    assert await _state(tpl_id) == before


async def test_undo_is_refused_after_a_later_edit_and_only_works_once(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    first = await _apply(client, tpl_id, _patch("scene", "START", label="Hall"))
    second = await _apply(client, tpl_id, _patch("scene", "START", label="Great hall"))

    # Act
    refused = await _undo(client, tpl_id, first.json()["change_id"])
    undone = await _undo(client, tpl_id, second.json()["change_id"])
    again = await _undo(client, tpl_id, second.json()["change_id"])
    first_now = await _undo(client, tpl_id, first.json()["change_id"])

    # Assert
    assert refused.status_code == 409
    assert "START" in refused.json()["detail"]
    assert undone.status_code == 200
    assert again.status_code == 409
    assert first_now.status_code == 200
    assert (await _state(tpl_id))["scene:START"]["label"] == "Start"


async def test_deleting_a_scene_can_be_undone(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    before = await _state(tpl_id)

    # Act
    deleted = await _apply(client, tpl_id, _patch("delete_scene", "START"))
    after = await _state(tpl_id)
    undone = await _undo(client, tpl_id, deleted.json()["change_id"])

    # Assert
    assert deleted.json()["applied_targets"] == ["delete_scene:START"], deleted.text
    assert {"scene:START", "entity:OLD_LIBRARIAN"}.isdisjoint(after)
    assert undone.status_code == 200, undone.text
    assert await _state(tpl_id) == before


async def test_a_deletion_with_other_patches_is_refused(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)
    patches = (_patch("delete_npc", "OLD_LIBRARIAN"), _patch("scene", "START", label="Hall"))

    # Act
    resp = await _apply(client, tpl_id, *patches)

    # Assert
    assert resp.status_code == 400
    assert "entity:OLD_LIBRARIAN" in await _state(tpl_id)


async def test_apply_reports_only_the_findings_it_caused(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure(USER)

    # Act
    harmless = await _apply(client, tpl_id, _patch("scene", "START", label="Hall"))
    harmful = await _apply(
        client, tpl_id, _patch("object", "SAFE_01", locked=True, item_to_unlock="NO_SUCH_KEY")
    )

    # Assert
    assert harmless.json()["new_findings"] == []
    assert any("NO_SUCH_KEY" in f["message"] for f in harmful.json()["new_findings"])


async def test_only_the_owner_can_undo(client, setup_test_db):
    # Arrange
    from backend.models.user import User

    tpl_id = await _seed_user_with_adventure(USER)
    applied = await _apply(client, tpl_id, _patch("scene", "START", label="Hall"))
    async with TestSessionLocal() as db:
        db.add(User(username="somebody", hashed_password="x", role="admin"))
        await db.commit()

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/changes/{applied.json()['change_id']}/undo",
        headers=_auth_headers("somebody"),
    )

    # Assert
    assert resp.status_code in (403, 404)


async def test_old_changes_are_dropped(setup_test_db, monkeypatch):
    # Arrange
    from backend.api.routes.adventures.editing import assistant_changes

    monkeypatch.setattr(assistant_changes, "_MAX_KEPT", 2)
    tpl_id = await _seed_user_with_adventure(USER)

    # Act
    async with TestSessionLocal() as db:
        for number in range(4):
            before = await read_template_state(db, tpl_id)
            scene = (await db.execute(select(WorldScene).limit(1))).scalar_one()
            scene.label = f"Room {number}"
            await assistant_changes.record_change(db, tpl_id, f"Change {number}", before)
        await db.commit()
        titles = (await db.execute(select(EditorChange.title).order_by(EditorChange.title))).all()

    # Assert
    assert [t for (t,) in titles] == ["Change 2", "Change 3"]
