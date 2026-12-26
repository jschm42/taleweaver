"""Imports keep all adventure settings, and an adventure's lifecycle spares imported sessions."""

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.template_reset import rebuild_template_world
from backend.core.config import settings
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.adventures.adventure_importer import AdventureTemplateImporter
from backend.engine.manifest_apply.apply import _assign_npc_inventories, _clear_world
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.session_exporter import SessionExporter
from backend.engine.sessions.session_importer import SessionImporter
from backend.engine.sessions.session_snapshot import restore_world
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from tests.conftest import TestSessionLocal

pytestmark = pytest.mark.asyncio

WORLD_MODELS = (WorldScene, WorldExit, WorldEntity)


@pytest.fixture
async def owner_id(auth_client, setup_test_db, monkeypatch, tmp_path) -> str:
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    async with TestSessionLocal() as db:
        return (await db.execute(select(User.id).limit(1))).scalar_one()


def _add_world(db, **owner) -> None:
    db.add_all(
        [
            WorldScene(id="INN", label="Inn", description="A warm room.", **owner),
            WorldScene(id="YARD", label="Yard", description="Mud.", **owner),
            WorldExit(id=f"X-{next(iter(owner.values()))}", from_scene_id="INN",
                      to_scene_id="YARD", label="Door", **owner),
            WorldEntity(id="HOST", entity_type="NPC", name="Host", description="The host.",
                        current_scene_id="INN", **owner),
        ]
    )  # fmt: skip


async def _seed_adventure(db, owner_id: str) -> AdventureTemplate:
    adventure = AdventureTemplate(
        id="iso-adv", owner_id=owner_id, title="Isolation", teaser="t", original_prompt="p",
        plot="p", rules="r", intro_text="i", completed_condition="c", age_rating=12,
    )  # fmt: skip
    adventure.sequence_progression_mode = "dynamic"
    adventure.dynamic_generation = {"max_npcs": 4, "scene_image_mode": "off"}
    db.add(adventure)
    await db.flush()
    _add_world(db, template_id=adventure.id)
    await db.commit()
    return adventure


async def _import_session(db, owner_id: str) -> str:
    """Exports a played session of the adventure and imports it again."""
    db.add(Avatar(id="iso-avatar", user_id=owner_id, name="Hero"))
    await db.flush()
    db.add(
        GameSession(id="iso-s", user_id=owner_id, avatar_id="iso-avatar", template_id="iso-adv",
                    adventure_title="Isolation")
    )  # fmt: skip
    await db.flush()
    db.add(
        SessionState(session_id="iso-s", user_id=owner_id, avatar_id="iso-avatar",
                     template_id="iso-adv", current_scene_id="INN")
    )  # fmt: skip
    _add_world(db, session_id="iso-s")
    await db.commit()
    content = await SessionExporter.export_ads(db, "iso-s")
    new_id = await SessionImporter.import_ads(db, content, owner_id)
    assert new_id
    return new_id


async def _world_rows(db, model, **owner) -> list:
    query = select(model).filter_by(**owner)
    return list((await db.execute(query)).scalars().all())


@pytest.mark.parametrize("archive", [True, False], ids=["adz", "adv"])
async def test_import_keeps_progression_mode_and_dynamic_generation(owner_id, archive):
    async with TestSessionLocal() as db:
        # Arrange
        await _seed_adventure(db, owner_id)
        if archive:
            content = await AdventureExporter.export_adz(db, "iso-adv")
        else:
            manifest = await AdventureExporter.build_full_manifest(db, "iso-adv")
            manifest = json.loads(json.dumps(manifest, default=str))
        await AdventureLogic.delete_adventure(db, "iso-adv")
        await db.commit()

        # Act
        if archive:
            assert await AdventureTemplateImporter.import_adz(db, content, owner_id=owner_id)
        else:
            assert await AdventureTemplateImporter.import_adv_manifest(
                db, manifest, owner_id=owner_id
            )

    # Assert
    async with TestSessionLocal() as db:
        imported = (await db.execute(select(AdventureTemplate))).scalars().one()
        assert imported.sequence_progression_mode == "dynamic"
        assert imported.dynamic_generation["max_npcs"] == 4
        assert imported.dynamic_generation["scene_image_mode"] == "off"


async def test_imported_session_owns_its_world(owner_id):
    async with TestSessionLocal() as db:
        await _seed_adventure(db, owner_id)
        session_id = await _import_session(db, owner_id)

        for model in WORLD_MODELS:
            rows = await _world_rows(db, model, session_id=session_id)
            assert rows and all(row.template_id is None for row in rows)
        assert (await db.get(GameSession, session_id)).template_id == "iso-adv"


async def _reset(db) -> None:
    await rebuild_template_world(db, await db.get(AdventureTemplate, "iso-adv"))


async def _apply(db) -> None:
    await _clear_world(db, "iso-adv")


async def _delete(db) -> None:
    await AdventureLogic.delete_adventure(db, "iso-adv")


@pytest.mark.parametrize("action", [_reset, _apply, _delete])
async def test_sessions_survive_changes_to_their_adventure(owner_id, action):
    """Also with rows of older imports, which still name the adventure."""
    async with TestSessionLocal() as db:
        # Arrange
        await _seed_adventure(db, owner_id)
        session_id = await _import_session(db, owner_id)
        for model in WORLD_MODELS:
            for row in await _world_rows(db, model, session_id=session_id):
                row.template_id = "iso-adv"
        await db.commit()

        # Act
        await action(db)
        await db.commit()

        # Assert
        counts = [len(await _world_rows(db, m, session_id=session_id)) for m in WORLD_MODELS]
        assert counts == [2, 1, 1]


async def test_restored_checkpoint_rows_belong_to_the_session_only(owner_id):
    async with TestSessionLocal() as db:
        await _seed_adventure(db, owner_id)
        session_id = await _import_session(db, owner_id)
        state = (
            await db.execute(select(SessionState).filter_by(session_id=session_id))
        ).scalar_one()

        await restore_world(
            db,
            state,
            {
                "entities": [
                    {
                        "id": "GONE",
                        "entity_type": "NPC",
                        "name": "G",
                        "description": "",
                        "current_scene_id": "INN",
                    }
                ]
            },
        )
        await db.commit()

        rows = await _world_rows(db, WorldEntity, session_id=session_id)
        assert [(row.id, row.template_id) for row in rows] == [("GONE", None)]


async def test_apply_gives_npc_items_to_the_template_only(owner_id):
    async with TestSessionLocal() as db:
        await _seed_adventure(db, owner_id)
        db.add(
            WorldEntity(id="HOST", entity_type="NPC", name="Host", description="", template_id="iso-adv",
                        session_id="other", current_scene_id="INN", inventory=[])
        )  # fmt: skip
        await db.commit()

        ctx = SimpleNamespace(db=db, template_id="iso-adv")
        await _assign_npc_inventories(ctx, {"HOST": ["KEY"]}, {"KEY": {"id": "KEY"}})
        await db.commit()

        [own] = await _world_rows(db, WorldEntity, session_id=None)
        [foreign] = await _world_rows(db, WorldEntity, session_id="other")
        assert (own.inventory, foreign.inventory) == ([{"id": "KEY"}], [])


async def test_export_leaves_out_session_rows(owner_id):
    async with TestSessionLocal() as db:
        await _seed_adventure(db, owner_id)
        db.add(
            WorldScene(id="SECRET", label="S", description="", template_id="iso-adv",
                       session_id="other")
        )  # fmt: skip
        await db.commit()

        manifest = await AdventureExporter.build_full_manifest(db, "iso-adv")

    assert {scene["id"] for scene in manifest["scenes"]} == {"INN", "YARD"}
