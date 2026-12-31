"""A turn never holds the SQLite write lock while a model answers (#276).

The in-memory database of the other tests has one connection and cannot show a lock, so these
tests run on a database file. Every faked model call writes through a second connection that does
not wait: it fails at once when the turn holds the lock.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import event, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.api.routes.adventures.dialog_routes import ensure_no_pending_dialog
from backend.api.routes.adventures.dialog_service import DialogChoiceResolver
from backend.core.llm_router import GameMasterLLM
from backend.engine.scripting.dialog import PENDING_DIALOG_KEY
from backend.engine.sessions.session_snapshot import dump_session
from backend.engine.turn.open_turn import NARRATING, OPEN_TURN_KEY, RECEIVED
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.avatar import Avatar
from backend.models.base import Base
from backend.models.chat import ChatMessage
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity, WorldScene
from tests.test_combat_encounters import SESSION_ID, _patch_dice, _seed

pytestmark = pytest.mark.asyncio

MESSAGE = "I grab the hot kettle."
NARRATION = "The kettle hisses."
PASS1 = "pass1"


class ModelDownError(RuntimeError):
    pass


class FakeModels:
    """Answers every model call after another connection wrote something."""

    def __init__(self, writer_engine) -> None:
        self._writer = writer_engine
        self.calls: list[str] = []
        self.blocked: list[str] = []
        self.failing: set[str] = set()
        self.intent: dict = {"narrative_description": "Hot!", "hp_change": -5}
        self.during: dict = {}

    async def answer(self, name: str) -> None:
        self.calls.append(name)
        try:
            async with self._writer.begin() as conn:
                await conn.execute(text("UPDATE users SET username = username || '+'"))
        except OperationalError:
            self.blocked.append(name)
            raise
        if name in self.during:
            await self.during[name]()
        await asyncio.sleep(0.01)
        if name in self.failing:
            raise ModelDownError(name)

    async def complex_task(self, _llm, *_args, response_model=None, **_kwargs):
        # Pass 1 gets a trimmed copy of the schema, built per feature set.
        is_pass1 = "narrative_description" in response_model.model_fields
        await self.answer(PASS1 if is_pass1 else response_model.__name__)
        if is_pass1:
            return response_model(**self.intent)
        return response_model()

    async def simple_task(self, _llm, *_args, operation="simple", **_kwargs):
        await self.answer(operation)
        return "A summary."

    async def stream(self, _llm, *_args, **_kwargs):
        async def chunks():
            await self.answer("stream")
            delta = SimpleNamespace(content=NARRATION)
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=None)])

        return chunks()


def _engine(path, busy_ms: int):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{path}", connect_args={"timeout": busy_ms / 1000}
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _wal(connection, _record):
        connection.execute("PRAGMA journal_mode=WAL")

    return engine


@pytest_asyncio.fixture
async def file_db(tmp_path):
    engine = _engine(tmp_path / "turn.db", busy_ms=2000)
    writer = _engine(tmp_path / "turn.db", busy_ms=0)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        user, _avatar, _state = await _seed(db)
        db.add(WorldScene(id="ARENA", session_id=SESSION_ID, label="Arena", description="Sand."))
        await db.commit()
    yield SimpleNamespace(sessions=sessions, writer=writer, user=user)
    await engine.dispose()
    await writer.dispose()


@pytest.fixture
def models(monkeypatch, file_db):
    fake = FakeModels(file_db.writer)

    def patched(method):
        async def call(llm, *args, **kwargs):
            return await method(llm, *args, **kwargs)

        return call

    monkeypatch.setattr(GameMasterLLM, "_get_decrypted_key", lambda *_a: "dummy")
    monkeypatch.setattr(GameMasterLLM, "aexecute_complex_task", patched(fake.complex_task))
    monkeypatch.setattr(GameMasterLLM, "aexecute_simple_task", patched(fake.simple_task))
    monkeypatch.setattr(GameMasterLLM, "stream_simple_task", patched(fake.stream))
    yield fake
    # Some callers survive a failed model call, so the lock is checked here for every test.
    assert fake.blocked == []


async def _send(file_db, message: str) -> list[str]:
    """One request: an own database session, like the chat endpoint."""
    async with file_db.sessions() as db:
        manager = GameTurnManager(db, SESSION_ID, file_db.user)
        return [chunk async for chunk in manager.process_turn(message)]


async def _saved(file_db):
    async with file_db.sessions() as db:
        state = (await db.execute(select(SessionState))).scalars().one()
        avatar = (await db.execute(select(Avatar))).scalars().one()
        rows = await db.execute(
            select(ChatMessage).order_by(ChatMessage.created_at, ChatMessage.id)
        )
        chat = [(m.role, m.content) for m in rows.scalars().all()]
    return SimpleNamespace(
        state=state,
        avatar=avatar,
        hp=avatar.hp,
        chat=chat,
        marker=state.entity_states.get(OPEN_TURN_KEY),
    )


def _events(chunks: list[str], name: str) -> list[dict]:
    prefix = f"event: {name}\ndata: "
    return [json.loads(c[len(prefix) :]) for c in chunks if c.startswith(prefix)]


def _lines(saved, role: str) -> list[str]:
    return [content for r, content in saved.chat if r == role]


async def _edit_state(file_db, change) -> None:
    async with file_db.sessions() as db:
        state = (await db.execute(select(SessionState))).scalars().one()
        change(state)
        await db.commit()


# --- the lock --------------------------------------------------------------------------------


async def test_others_can_write_during_both_passes(file_db, models):
    chunks = await _send(file_db, MESSAGE)

    assert _events(chunks, "final") and not _events(chunks, "error")
    assert models.calls[0] == PASS1 and "stream" in models.calls
    saved = await _saved(file_db)
    assert saved.hp == 95
    assert _lines(saved, "user") == [MESSAGE]
    assert _lines(saved, "assistant") == [NARRATION]
    assert saved.marker is None


async def test_others_can_write_during_rule_checks_after_a_roll(file_db, models, monkeypatch):
    """The dice roll is a message of this turn; the reveal check then asks a small model."""
    async with file_db.sessions() as db:
        db.add(
            WorldEntity(
                id="COIN", session_id=SESSION_ID, name="Coin", description="A coin.", entity_type="OBJECT",
                current_scene_id="ARENA", is_hidden=True, reveal_rule="searching the sand",
            )
        )  # fmt: skip
        await db.commit()
    models.intent["requested_skill_checks"] = [
        {"stat": "dexterity", "difficulty": "easy", "reason": "Grab"}
    ]
    monkeypatch.setattr("backend.engine.checks.state.random.randint", lambda *_a: 15)

    chunks = await _send(file_db, MESSAGE)

    assert not _events(chunks, "error")
    assert models.calls.count("DiscoveryCheckResponse") == 2
    saved = await _saved(file_db)
    roles = [r for r, _ in saved.chat]
    assert roles[0] == "user" and "DEXTERITY CHECK" in saved.chat[1][1]


async def test_a_retry_keeps_the_die(file_db, models, monkeypatch):
    """The turn breaks off after the roll and before the outcome: no second chance."""
    dice = iter([3, 20])
    monkeypatch.setattr("backend.engine.checks.state.random.randint", lambda *_a: next(dice))
    models.intent["requested_skill_checks"] = [{"stat": "dexterity", "reason": "Grab"}]

    async def broken(*_args, **_kwargs):
        raise ModelDownError("guardrail")

    with monkeypatch.context() as patch:
        patch.setattr(
            "backend.engine.turn.turn_manager.TurnGuardrailsManager._enforce_soft_rules", broken
        )
        assert _events(await _send(file_db, MESSAGE), "error")
    marker = (await _saved(file_db)).marker
    assert (marker["phase"], marker["die"]) == (RECEIVED, 3)

    chunks = await _send(file_db, MESSAGE)
    assert "Roll: 3 " in "".join(chunks)
    assert next(dice) == 20


async def test_others_can_write_during_history_compression(file_db, models):
    await _edit_state(file_db, lambda s: setattr(s, "max_memory_turns", 1))
    await _send(file_db, "I wait.")
    await _send(file_db, "I wait longer.")

    assert "history_compression" in models.calls
    assert (await _saved(file_db)).state.compressed_history["summary"] == "A summary."


@pytest.mark.parametrize("command", ["/suggest", "/fight GOBLIN"])
async def test_others_can_write_during_calls_of_commands(file_db, models, command):
    chunks = await _send(file_db, command)

    assert models.calls and _events(chunks, "final")


async def test_others_can_write_while_a_choice_is_narrated(file_db, models):
    dialog = {
        "id": "d1",
        "prompt": "Well?",
        "options": [{"index": 1, "label": "Yes"}],
        "handler": "missing",
        "narrate": True,
    }
    await _edit_state(file_db, lambda s: setattr(s, "entity_states", {PENDING_DIALOG_KEY: dialog}))
    async with file_db.sessions() as db:
        resolver = await DialogChoiceResolver.create(db, SESSION_ID, file_db.user)
        await resolver.resolve("d1", 1, None)

    assert models.calls == ["dialog_choice_narration"]
    saved = await _saved(file_db)
    assert _lines(saved, "assistant") == ["A summary."]
    assert PENDING_DIALOG_KEY not in saved.state.entity_states


async def test_others_can_write_during_a_combat_event_and_the_fight_is_saved(
    file_db, models, monkeypatch
):
    _patch_dice(monkeypatch)
    monkeypatch.setattr("backend.engine.turn.turn_manager.random.random", lambda: 0.0)
    seen = []

    async def look():
        seen.append((await _saved(file_db)).state.entity_states["__combat__"])

    await _send(file_db, "/fight GOBLIN")
    models.during["combat.special_event"] = look
    await _send(file_db, "attack")

    # A turn that broke off here goes on after the goblin, which already struck.
    assert seen[0]["turn"] == "enemy" and seen[0]["turn_index"] == 2
    assert (await _saved(file_db)).state.entity_states["__combat__"]["turn"] == "player"


async def test_changes_of_others_during_the_narration_survive(file_db, models):
    """E.g. a cut-scene confirmed while the narration streams."""

    def note(state):
        state.entity_states = {**state.entity_states, "__seen__": {"intro": True}}
        state.narration_style = "concise"

    models.during["stream"] = lambda: _edit_state(file_db, note)

    await _send(file_db, MESSAGE)

    saved = await _saved(file_db)
    assert saved.state.entity_states["__seen__"] == {"intro": True}
    assert saved.state.narration_style == "concise"
    assert saved.state.in_game_time == 5


# --- a turn that breaks off ------------------------------------------------------------------


async def test_retry_after_a_failed_pass_1_runs_the_whole_turn(file_db, models):
    models.failing = {PASS1}
    chunks = await _send(file_db, MESSAGE)
    broken = await _saved(file_db)
    assert _events(chunks, "error") and broken.hp == 100
    assert broken.marker["phase"] == RECEIVED

    models.failing = set()
    await _send(file_db, MESSAGE)

    saved = await _saved(file_db)
    assert saved.hp == 95
    assert _lines(saved, "user") == [MESSAGE]
    assert _lines(saved, "assistant") == [NARRATION]


async def test_another_message_takes_the_unjudged_one_back(file_db, models):
    models.failing = {PASS1}
    await _send(file_db, MESSAGE)
    models.failing = set()

    await _send(file_db, "I leave the kettle alone.")

    saved = await _saved(file_db)
    assert _lines(saved, "user") == ["I leave the kettle alone."]
    assert saved.hp == 95 and saved.marker is None


async def test_retry_after_a_failed_narration_applies_nothing_twice(file_db, models):
    models.failing = {"stream"}
    chunks = await _send(file_db, MESSAGE)
    broken = await _saved(file_db)
    assert _events(chunks, "error")[0]["retryable"] is True
    assert broken.hp == 95 and broken.marker["phase"] == NARRATING

    models.failing, models.calls = set(), []
    chunks = await _send(file_db, MESSAGE)

    saved = await _saved(file_db)
    assert models.calls == ["stream"]
    assert _events(chunks, "final")
    assert saved.hp == 95 and saved.marker is None
    assert _lines(saved, "user") == [MESSAGE]
    assert _lines(saved, "assistant") == [NARRATION]
    assert "You lose 5 HP." in _lines(saved, "system")
    assert saved.state.in_game_time == 5


async def test_another_message_keeps_the_applied_outcome(file_db, models):
    models.failing = {"stream"}
    await _send(file_db, MESSAGE)
    models.failing = set()

    await _send(file_db, "I drop it.")

    saved = await _saved(file_db)
    assert _lines(saved, "user") == [MESSAGE, "I drop it."]
    assert saved.hp == 90 and saved.marker is None


@pytest.mark.parametrize(("stop_at", "hp"), [(PASS1, 100), ("stream", 95)])
async def test_a_lost_connection_can_be_retried(file_db, models, stop_at, hp):
    reached = asyncio.Event()

    async def hang():
        reached.set()
        await asyncio.sleep(30)

    models.during = {stop_at: hang}
    request = asyncio.create_task(_send(file_db, MESSAGE))
    await asyncio.wait_for(reached.wait(), 5)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    assert (await _saved(file_db)).hp == hp

    models.during = {}
    await _send(file_db, MESSAGE)

    saved = await _saved(file_db)
    assert saved.hp == 95 and saved.marker is None
    assert _lines(saved, "user") == [MESSAGE]
    assert _lines(saved, "assistant") == [NARRATION]


async def test_retry_passes_the_dialog_its_turn_opened(file_db, models):
    models.failing = {"stream"}
    await _send(file_db, MESSAGE)
    dialog = {"id": "d1", "prompt": "Well?", "options": ["Yes", "No"]}
    await _edit_state(
        file_db,
        lambda s: setattr(s, "entity_states", {**s.entity_states, PENDING_DIALOG_KEY: dialog}),
    )

    async with file_db.sessions() as db:
        await ensure_no_pending_dialog(db, SESSION_ID, file_db.user, MESSAGE)
        with pytest.raises(HTTPException) as blocked:
            await ensure_no_pending_dialog(db, SESSION_ID, file_db.user, "Something else")
    assert blocked.value.status_code == 409


async def test_a_save_state_never_contains_an_open_turn(file_db, models):
    models.failing = {"stream"}
    await _send(file_db, MESSAGE)
    saved = await _saved(file_db)

    dump = dump_session(
        SimpleNamespace(status="active", status_note=None), saved.state, saved.avatar
    )

    assert saved.marker and OPEN_TURN_KEY not in dump["session_state"]["entity_states"]


async def test_a_failed_rest_narration_does_not_swallow_the_next_rest(file_db, models):
    async with file_db.sessions() as db:
        await db.execute(text("UPDATE adventure_templates SET clock_enabled = 1"))
        await db.commit()
    models.failing = {"stream"}
    await _send(file_db, "/rest 2h")
    first = await _saved(file_db)

    models.failing = set()
    await _send(file_db, "/rest 2h")

    saved = await _saved(file_db)
    assert first.marker is None and first.state.in_game_time == 120
    assert saved.state.in_game_time == 240
