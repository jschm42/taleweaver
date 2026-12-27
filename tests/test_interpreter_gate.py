"""Arrivals without Pass 1 and the token usage of a turn (docs/specs/input_modes.md)."""

import json
from types import SimpleNamespace

import pytest

from backend.core.turn_usage import record_response, record_stream, start_turn_usage
from backend.engine.turn.interpreter_gate import (
    CHAPTER_GOAL,
    SOFT_RULES,
    WIN_CONDITION,
    judgement_reason,
)
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal
from tests.test_game_loop import _seed_game_context

HARD_CHAPTER = {"id": "SEQ", "order": 1, "title": "Road", "required_scene_id": "FAR_AWAY"}
SOFT_RULE = {"id": "RULE", "condition": "The hero enters the tavern"}


class _FakeLLM:
    """Pass 2 answers; any small-model call is counted and fails."""

    small_calls = 0

    def __init__(self, *_args, model_category: str = "", **_kwargs):
        self.category = model_category

    async def aexecute_complex_task(self, *_args, **_kwargs):
        type(self).small_calls += 1
        raise RuntimeError("Pass 1 was called")

    async def stream_simple_task(self, _system, user_prompt, *_args, messages=None, **kwargs):
        async def chunks():
            delta = SimpleNamespace(content="You arrive.")
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=delta, finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=5),
            )

        return record_stream(chunks(), messages, kwargs.get("phase"))


@pytest.fixture
def fake_llm(monkeypatch):
    _FakeLLM.small_calls = 0
    monkeypatch.setattr("backend.engine.turn.turn_manager.GameMasterLLM", _FakeLLM)
    return _FakeLLM


async def _manager(db, sequences: list[dict]) -> GameTurnManager:
    user, adv, _avatar, state = await _seed_game_context(db)
    adv.sequences = sequences
    adv.strict_rules = True
    state.active_sequence_id = sequences[0]["id"] if sequences else None
    await db.commit()
    manager = GameTurnManager(db, state.session_id, user)
    await manager.initialize()
    return manager


async def _arrive(manager: GameTurnManager) -> list[str]:
    manager.current_user_message = "/traverse_exit NORTH"
    manager.arrival_narration = True
    return [c async for c in manager._run_llm_cycle("[SCENE_TRANSITION] You enter.", False)]


def _state(**fields):
    return SimpleNamespace(**{"active_sequence_id": "SEQ", "entity_states": {}, **fields})


@pytest.mark.parametrize(
    ("chapter", "expected"),
    [
        (HARD_CHAPTER, ""),
        ({"id": "SEQ", "order": 1}, CHAPTER_GOAL),
        ({**HARD_CHAPTER, "soft_rules": [SOFT_RULE]}, SOFT_RULES),
    ],
)
def test_judgement_reason_of_the_active_chapter(chapter, expected):
    # Act / Assert
    assert judgement_reason(SimpleNamespace(sequences=[chapter]), _state()) == expected


def test_judgement_reason_without_chapters_depends_on_the_win_condition():
    # Arrange
    state = _state(active_sequence_id=None)
    prose = SimpleNamespace(sequences=[], completed_condition="Peace returns")
    guarded = SimpleNamespace(
        sequences=[], completed_condition="Peace", completed_guard_expression="tw.vars.get('P')"
    )

    # Act / Assert
    assert judgement_reason(prose, state) == WIN_CONDITION
    assert judgement_reason(guarded, state) == ""


@pytest.mark.asyncio
async def test_arrival_skips_pass1_but_reveals_guarded_npcs(setup_test_db, fake_llm):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [HARD_CHAPTER])
        scout = WorldEntity(
            id="SCOUT",
            session_id=manager.state.session_id,
            entity_type="NPC",
            name="Scout",
            description="A scout.",
            current_scene_id=manager.state.current_scene_id,
            is_hidden=True,
            metadata_json={"reveal_guard_expression": "True"},
        )
        db.add(scout)
        await db.commit()

        # Act
        chunks = await _arrive(manager)

        # Assert
        assert fake_llm.small_calls == 0
        assert any("You arrive." in c for c in chunks)
        assert any(c.startswith("event: final") for c in chunks)
        assert manager.state.entity_states["SCOUT"]["is_hidden"] is False


@pytest.mark.asyncio
async def test_arrival_keeps_pass1_while_the_chapter_needs_judgement(setup_test_db, fake_llm):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [{**HARD_CHAPTER, "soft_rules": [SOFT_RULE]}])

        # Act
        await _arrive(manager)

        # Assert
        assert fake_llm.small_calls == 1


@pytest.mark.asyncio
async def test_prologue_skips_pass1_and_reports_its_usage(setup_test_db, fake_llm):
    async with TestSessionLocal() as db:
        # Arrange: even a chapter that needs judgement, because no player action happened yet
        manager = await _manager(db, [{**HARD_CHAPTER, "soft_rules": [SOFT_RULE]}])

        # Act
        chunks = [c async for c in manager.process_turn("")]

        # Assert
        final = next(c for c in chunks if c.startswith("event: final"))
        usage = json.loads(final.split("data: ", 1)[1])["llm_usage"]
        assert fake_llm.small_calls == 0
        assert usage["interpreted"] is False
        assert (usage["calls"], usage["input_tokens"], usage["output_tokens"]) == (1, 100, 5)
        assert list(usage["groups"]) == ["narration"]


@pytest.mark.asyncio
async def test_free_text_still_runs_pass1(setup_test_db, fake_llm):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [HARD_CHAPTER])

        # Act
        _ = [c async for c in manager.process_turn("I dance.")]

        # Assert
        assert fake_llm.small_calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["/inspect Ledger", "/search Ledger"])
async def test_inspect_and_search_commands_are_guarded_without_llm(
    setup_test_db, monkeypatch, command
):
    async with TestSessionLocal() as db:
        # Arrange
        manager = await _manager(db, [HARD_CHAPTER])
        db.add(
            WorldEntity(
                id="LEDGER",
                session_id=manager.state.session_id,
                entity_type="OBJECT",
                name="Ledger",
                description="A ledger.",
                current_scene_id="ELSEWHERE",
            )
        )
        await db.commit()

        def no_llm():
            raise AssertionError("The command names its target")

        monkeypatch.setattr(manager.guardrails, "_small_llm", no_llm)

        # Act
        chunks = [c async for c in manager.process_turn(command)]

        # Assert
        assert any("You cannot inspect or search 'Ledger'" in c for c in chunks)


def test_usage_groups_calls_and_estimates_missing_numbers():
    # Arrange
    usage = start_turn_usage()
    reported = SimpleNamespace(
        choices=[], usage=SimpleNamespace(prompt_tokens=50, completion_tokens=7)
    )
    unreported = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="12345678"))], usage=None
    )

    # Act
    record_response(reported, [], "mechanics")
    record_response(unreported, [{"role": "user", "content": "1234"}], None)

    # Assert
    summary = usage.as_dict()
    assert summary["interpreted"] is True and summary["estimated"] is True
    assert (summary["calls"], summary["input_tokens"], summary["output_tokens"]) == (2, 51, 9)
    assert summary["groups"]["other"]["input_tokens"] == 1
