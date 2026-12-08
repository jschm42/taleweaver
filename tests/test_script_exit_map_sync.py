"""Script exit (un)locks reach the session's world map, not only the exit rows."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.engine.interaction.script_item_apply import sync_exit_rows
from backend.engine.scripting.runner import ScriptChangeset
from backend.models.world_entity import WorldExit
from backend.models.world_map import WorldMap
from tests.conftest import TestSessionLocal


@pytest.mark.asyncio
async def test_script_unlock_updates_exit_row_and_map_edge(setup_test_db):
    # Arrange
    async with TestSessionLocal() as db:
        db.add(
            WorldExit(
                session_id="sess_exit_map",
                from_scene_id="HALL",
                to_scene_id="VAULT",
                label="vault door",
                exit_type="bidirectional",
                is_locked=True,
            )
        )
        await db.flush()
        state = SimpleNamespace(session_id="sess_exit_map", template_id=None)
        changeset = ScriptChangeset(
            exit_updates=[{"from_scene_id": "vault", "to_scene_id": "hall", "is_locked": False}]
        )

        # Act
        await sync_exit_rows(db, state, changeset)

        # Assert
        exit_row = (
            await db.execute(select(WorldExit).where(WorldExit.session_id == "sess_exit_map"))
        ).scalar_one()
        world_map = (
            await db.execute(select(WorldMap).where(WorldMap.session_id == "sess_exit_map"))
        ).scalar_one()
        assert exit_row.is_locked is False
        assert world_map.edges == [
            {
                "from": "VAULT",
                "to": "HALL",
                "label": "",
                "is_locked": False,
                "exit_type": "bidirectional",
            }
        ]
