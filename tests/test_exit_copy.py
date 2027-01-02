"""Exits keep their unlock guard, scripts and texts in every copy a session gets."""

from httpx import AsyncClient
from sqlalchemy import select

from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.session_cloning import clone_exit
from backend.engine.sessions.session_exporter import SessionExporter
from backend.engine.sessions.session_importer import SessionImporter
from backend.engine.world.exit_fields import EXIT_CONTENT_FIELDS, EXIT_SCRIPT_FIELDS
from backend.models.game_session import GameSession
from backend.models.world_entity import WorldExit, WorldScene
from tests.conftest import TestSessionLocal

_ROW_COLUMNS = {"id", "template_id", "session_id", "created_at", "updated_at"}
_SCRIPTS = {field: f"# {field}" for field in EXIT_SCRIPT_FIELDS} | {
    "unlock_expression": "tw.flags.get('CAVE_KNOWN')",
    "on_unlock_failure_script": "tw.vars.set('tried', True)",
    "on_unlock_failure_text": "The bramble does not give way.",
}


def _scripts(row: WorldExit) -> dict[str, str]:
    return {field: getattr(row, field) for field in EXIT_SCRIPT_FIELDS}


async def _session_exit(session_id: str) -> WorldExit:
    async with TestSessionLocal() as db:
        rows = await db.execute(
            select(WorldExit).where(
                WorldExit.session_id == session_id, WorldExit.to_scene_id == "CAVE"
            )
        )
        return rows.scalars().one()


async def _start_guarded_session(client: AsyncClient) -> str:
    created = await client.post(
        "/api/adventures/", json={"title": "Guarded Exit", "avatar_name": "Hero"}
    )
    template_id = created.json()["adventure_id"]
    async with TestSessionLocal() as db:
        start = await AdventureLogic.resolve_initial_scene_id(db, template_id)
        db.add(WorldScene(id="CAVE", template_id=template_id, label="Cave", description="C"))
        db.add(
            WorldExit(
                template_id=template_id,
                from_scene_id=start,
                to_scene_id="CAVE",
                label="Bramble",
                is_locked=True,
                **_SCRIPTS,
            )
        )
        await db.commit()
    started = await client.post(f"/api/adventures/{template_id}/sessions/start", json={})
    assert started.status_code == 201, started.text
    return started.json()["game_id"]


def test_every_exit_column_is_copied():
    columns = {column.key for column in WorldExit.__table__.columns}
    assert set(EXIT_CONTENT_FIELDS) == columns - _ROW_COLUMNS


def test_clone_shares_no_json_with_the_source():
    source = WorldExit(from_scene_id="A", to_scene_id="B", label="Door", checks=[{"id": "c"}])
    copy = clone_exit(source, "session")
    assert copy.checks == source.checks and copy.checks is not source.checks


async def test_started_session_keeps_the_unlock_guard(auth_client: AsyncClient):
    game_id = await _start_guarded_session(auth_client)
    session_exit = await _session_exit(game_id)
    assert _scripts(session_exit) == _SCRIPTS

    refused = await auth_client.post(f"/api/adventures/{game_id}/exits/{session_exit.id}/unlock")
    assert refused.status_code == 403, refused.text
    assert (await _session_exit(game_id)).is_locked


async def test_exported_and_imported_session_keeps_exit_scripts(auth_client: AsyncClient):
    game_id = await _start_guarded_session(auth_client)
    async with TestSessionLocal() as db:
        owner_id = (await db.get(GameSession, game_id)).user_id
        archive = await SessionExporter.export_ads(db, game_id)
        imported_id = await SessionImporter.import_ads(db, archive, owner_id=owner_id)
    assert imported_id and imported_id != game_id
    assert _scripts(await _session_exit(imported_id)) == _SCRIPTS
