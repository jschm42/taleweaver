"""Chapters finished without a turn (switch, lock) are completed on load, with their hooks."""

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.chat_snapshot import apply_pending_sequence_progress
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.chat import ChatMessage
from tests.conftest import TestSessionLocal
from tests.test_game_loop import _seed_game_context

FIRST = {
    "id": "SEQ_1",
    "order": 1,
    "title": "The Lift",
    "exp_reward": 100,
    "guard_expression": "tw.vars.get('lift_open') == True",
    "on_end_sequence_script": "tw.story.narrate('The chains take up a weight.')",
}
SECOND = {
    "id": "SEQ_2",
    "order": 2,
    "title": "Below",
    "guard_expression": "tw.vars.get('found') == True",
    "on_start_sequence_script": "tw.vars.set('descended', True)",
    "on_start_sequence_text": "The air grows cold.",
}


async def _manager(db, sequences: list[dict], lift_open: bool = True) -> GameTurnManager:
    user, adventure, _avatar, state = await _seed_game_context(db)
    adventure.sequences = sequences
    state.active_sequence_id = "SEQ_1"
    state.entity_states = {"__script_vars__": {"lift_open": lift_open}}
    await db.commit()
    manager = GameTurnManager(db, "session-1", user)
    await manager.initialize()
    return manager


async def _load(manager: GameTurnManager) -> bool:
    return await apply_pending_sequence_progress(
        manager.db, manager.state, manager.adventure, manager.avatar, manager.user
    )


async def _messages(db) -> list[str]:
    return list((await db.execute(select(ChatMessage.content))).scalars().all())


@pytest.mark.asyncio
async def test_completion_on_load_runs_end_and_start_hooks_once(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [FIRST, SECOND])

        # Act
        changed = [await _load(manager), await _load(manager)]

        # Assert
        assert changed == [True, False]
        assert manager.state.active_sequence_id == "SEQ_2"
        assert manager.state.entity_states["__script_vars__"]["descended"] is True
        messages = await _messages(db)
        assert messages.count("The chains take up a weight.") == 1
        assert messages.count("The air grows cold.") == 1


@pytest.mark.asyncio
async def test_last_chapter_completed_on_load_runs_its_end_hook(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [FIRST])

        # Act
        await _load(manager)

        # Assert
        assert "The chains take up a weight." in await _messages(db)
        assert manager.state.session.status == "completed"


@pytest.mark.asyncio
async def test_game_over_in_the_end_hook_ends_the_adventure(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        script = "tw.game.game_over('The lift falls.')"
        manager = await _manager(db, [{**FIRST, "on_end_sequence_script": script}, SECOND])

        # Act
        await _load(manager)

        # Assert
        assert manager.state.session.status == "game_over"


@pytest.mark.asyncio
async def test_open_chapter_runs_no_hooks_on_load(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [FIRST, SECOND], lift_open=False)

        # Act / Assert
        assert await _load(manager) is False
        assert await _messages(db) == []
