"""The player's silent protagonist option: settings, sheet snapshot and the Pass 2 prompt."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.session_state_settings import (
    apply_state_settings,
    has_state_settings,
)
from backend.core import prompts
from backend.engine.rules.rule_engine import GameEvent
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.turn.silent_protagonist import (
    silent_protagonist_reminder,
    silent_protagonist_rule,
)
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.schemas.session import GameSessionUpdate
from tests.conftest import TestSessionLocal
from tests.test_game_loop import _llm_call_text, _seed_game_context

SILENT_REMINDER = "SILENT PROTAGONIST: Hero stays silent"
SPEAKING_REMINDER = "SPEAKING PROTAGONIST: Hero is the protagonist and speaks too"


def test_has_state_settings_detects_silent_protagonist():
    # Arrange
    on = GameSessionUpdate(silent_protagonist=True)
    off = GameSessionUpdate(silent_protagonist=False)
    empty = GameSessionUpdate()

    # Act / Assert
    assert has_state_settings(on)
    assert has_state_settings(off)
    assert not has_state_settings(empty)


def test_apply_state_settings_sets_and_clears_silent_protagonist():
    # Arrange
    state = SessionState(session_id="s-1", silent_protagonist=False)

    # Act
    apply_state_settings(state, GameSessionUpdate(silent_protagonist=True))
    turned_on = state.silent_protagonist
    apply_state_settings(state, GameSessionUpdate(narration_style="epic"))
    untouched = state.silent_protagonist
    apply_state_settings(state, GameSessionUpdate(silent_protagonist=False))

    # Assert
    assert turned_on is True
    assert untouched is True
    assert state.silent_protagonist is False


def test_rule_and_reminder_follow_the_switch():
    # Arrange
    silent = SimpleNamespace(silent_protagonist=True)
    talking = SimpleNamespace(silent_protagonist=False)
    hero = SimpleNamespace(name=" Hero ")

    # Act / Assert
    persona_rule = prompts.GM_PROTAGONIST_PERSONA_RULE
    assert silent_protagonist_rule(silent) == prompts.GM_SILENT_PROTAGONIST_RULE + persona_rule
    assert silent_protagonist_rule(talking) == prompts.GM_SPEAKING_PROTAGONIST_RULE + persona_rule
    assert silent_protagonist_reminder(silent, hero).startswith(SILENT_REMINDER)
    assert silent_protagonist_reminder(talking, hero).startswith(SPEAKING_REMINDER)
    assert "The protagonist stays silent" in silent_protagonist_reminder(silent, None)


@pytest.mark.parametrize("silent", [True, False])
async def test_character_sheet_carries_silent_protagonist(setup_test_db, silent):
    # Arrange
    async with TestSessionLocal() as db:
        _user, _adv, _avatar, state = await _seed_game_context(db)
        state.silent_protagonist = silent
        await db.commit()
        avatar = await db.get(Avatar, "av-1")

        # Act
        sheet = await AdventureLogic.build_sheet_snapshot(avatar, state, db)

    # Assert
    assert sheet["silent_protagonist"] is silent


async def _narration_prompt_text(db, monkeypatch, user) -> str:
    """Run one turn with mocked models and return the full Pass 2 prompt text."""
    llm = MagicMock()
    llm.aexecute_complex_task = AsyncMock(
        return_value=GameEvent(narrative_description="You look around.")
    )

    async def stream(*_args, **_kwargs):
        yield MagicMock(choices=[MagicMock(delta=MagicMock(content="Quiet."))])

    llm.stream_simple_task = AsyncMock(return_value=stream())
    monkeypatch.setattr("backend.engine.turn.turn_manager.GameMasterLLM", lambda *_a, **_k: llm)
    manager = GameTurnManager(db, "session-1", user)
    async for _chunk in manager.process_turn("I look around"):
        pass
    return _llm_call_text(llm.stream_simple_task.call_args)


@pytest.mark.parametrize("silent", [True, False])
async def test_narration_prompt_follows_silent_protagonist(setup_test_db, monkeypatch, silent):
    # Arrange
    async with TestSessionLocal() as db:
        user, _adv, _avatar, state = await _seed_game_context(db)
        state.silent_protagonist = silent
        await db.commit()

        # Act
        text = await _narration_prompt_text(db, monkeypatch, user)

    # Assert
    assert (prompts.GM_SILENT_PROTAGONIST_RULE in text) is silent
    assert (SILENT_REMINDER in text) is silent
    # Off (the default), the hero gets its own voice: the narration rules only let PRESENT NPCs speak.
    assert (prompts.GM_SPEAKING_PROTAGONIST_RULE in text) is not silent
    assert (SPEAKING_REMINDER in text) is not silent


@pytest.mark.parametrize("silent", [True, False])
async def test_narration_prompt_carries_the_heros_personality(setup_test_db, monkeypatch, silent):
    # Arrange
    async with TestSessionLocal() as db:
        user, _adv, _avatar, state = await _seed_game_context(db)
        state.silent_protagonist = silent
        avatar = await db.get(Avatar, "av-1")
        avatar.character = "Sarcastic and wary"
        avatar.goal = "Find the lost sister"
        await db.commit()

        # Act
        text = await _narration_prompt_text(db, monkeypatch, user)

    # Assert
    assert "Sarcastic and wary" in text
    assert "Find the lost sister" in text
    assert prompts.GM_PROTAGONIST_PERSONA_RULE.strip() in text


def test_only_the_narration_state_block_carries_the_personality():
    # Arrange
    hero = Avatar(name="Hero", character="Sarcastic  and wary", goal="", stats={}, inventory=[])

    # Act
    narration = MemoryManager.build_state_block(hero, location_detail_level="full")
    mechanics = MemoryManager.build_state_block(hero, location_detail_level="concise")

    # Assert
    assert '"character":"Sarcastic and wary"' in narration
    assert '"goal"' not in narration
    assert "Sarcastic" not in mechanics


async def test_session_update_stores_silent_protagonist(auth_client):
    # Arrange
    from tests.test_adventures_api import _create_adventure

    ids = await _create_adventure(auth_client, "Silent Hero Quest")

    # Act
    resp = await auth_client.patch(
        f"/api/adventures/sessions/{ids['game_id']}", json={"silent_protagonist": True}
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert resp.json()["silent_protagonist"] is True
    async with TestSessionLocal() as db:
        state = (
            (
                await db.execute(
                    select(SessionState).where(SessionState.session_id == ids["game_id"])
                )
            )
            .scalars()
            .first()
        )
    assert state.silent_protagonist is True
