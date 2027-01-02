"""Resting: ``/rest <duration>`` moves the clock on purpose (docs/specs/resting.md)."""

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.engine.features.rules import is_clock_running
from backend.engine.rules.game_clock import CLOCK_STATE_KEY
from backend.engine.rules.npc_routines import ROUTINES_STATE_KEY
from backend.engine.rules.rest_time import can_rest, parse_rest, rest_usage
from backend.engine.time.day_clock import DayMoment
from backend.engine.turn.rest_flow import is_rest_command
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.chat import ChatMessage
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal
from tests.test_combat_encounters import SESSION_ID, _npc, _seed

HALF_PAST_NINE_PM = DayMoment(day=3, minute=21 * 60 + 30)
HOURGLASSES = {
    "unit_name": "Hourglass",
    "unit_name_plural": "Hourglasses",
    "sub_unit_name": "Grain",
    "ticks_per_unit": 60,
}


# --- durations -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8h", 480),
        ("1h 30m", 90),
        ("1:30", 90),
        ("45 minutes", 45),
        ("2 hours", 120),
        ("8", 480),
        ("until 07:00", 570),
        ("UNTIL  dawn", 450),
        ("until morning", 570),
        ("until midnight", 150),
        ("until 21:30", 1440),
        ("24h", 1440),
        ("25h", None),
        ("90", None),
        ("0", None),
        ("-2h", None),
        ("until tomorrow", None),
        ("a while", None),
    ],
)
def test_parse_rest_on_a_day_clock(raw, expected):
    assert parse_rest(raw, HALF_PAST_NINE_PM, "relative", {}) == expected


def test_parse_rest_uses_the_adventures_own_day_phases():
    config = {"day_phases": {"dawn": "06:00", "day": "08:00", "dusk": "19:00", "night": "21:00"}}
    assert parse_rest("until dawn", HALF_PAST_NINE_PM, "relative", config) == 510


def test_parse_rest_counts_units_without_a_time_of_day():
    assert parse_rest("2", None, "custom_units", HOURGLASSES) == 120
    assert parse_rest("until dawn", None, "custom_units", HOURGLASSES) is None
    assert "24 Hourglasses" in rest_usage("custom_units", HOURGLASSES)


def test_only_rest_with_a_duration_skips_time():
    assert is_rest_command("/rest 8h") and is_rest_command("/REST until dawn")
    assert not is_rest_command("/rest") and not is_rest_command("/restore 2")


def test_can_rest_needs_a_running_clock():
    on = SimpleNamespace(clock_enabled=True, features=None)
    off = SimpleNamespace(clock_enabled=False, features=None)
    assert is_clock_running(on) and can_rest(on, {})
    assert not can_rest(off, {})
    assert not can_rest(on, {CLOCK_STATE_KEY: {"paused": True}})


# --- the command -----------------------------------------------------------------------------


class _Narration:
    """Stands in for the LLM cycle and notes what the rest asked it to tell."""

    def __init__(self, chunk: str = "event: final\ndata: {}\n\n") -> None:
        self.chunk = chunk
        self.prompts: list[str] = []

    async def run(self, manager, prompt, _visualize, language=None, narration_only=False):
        assert manager.arrival_narration is True and manager.clock_settled is True
        self.prompts.append(prompt)
        yield self.chunk


@pytest.fixture
def narration(monkeypatch):
    fake = _Narration()

    async def run(manager, *args, **kwargs):
        async for chunk in fake.run(manager, *args, **kwargs):
            yield chunk

    monkeypatch.setattr(GameTurnManager, "_run_llm_cycle", run)
    return fake


async def _seed_rest(db, *, clock=True, scripts=(), states=None, **avatar):
    user, hero, state = await _seed(db)
    adventure = await db.get(AdventureTemplate, "adv-enc")
    adventure.clock_enabled = clock
    adventure.time_system = "relative"
    adventure.time_config = {"start_time": "21:30"}
    adventure.original_manifest = {"scripts": list(scripts)}
    db.add_all(
        WorldScene(id=scene, session_id=SESSION_ID, label=scene.title(), description="x")
        for scene in ("ARENA", "TAVERN")
    )
    state.entity_states = dict(states or {})
    for key, value in avatar.items():
        setattr(hero, key, value)
    await db.commit()
    return user


async def _rest(user, db, command):
    manager = GameTurnManager(db, SESSION_ID, user)
    chunks = [chunk async for chunk in manager.process_turn(command)]
    return manager, chunks


async def _lines(db, role="system"):
    res = await db.execute(select(ChatMessage.content).where(ChatMessage.role == role))
    return [content for content in res.scalars().all()]


def _script(script_id, at, code):
    return {"id": script_id, "trigger": "on_time_reached", "target_id": at, "code": code}


@pytest.mark.asyncio
async def test_rest_jumps_the_clock_once_and_narrates(setup_test_db, narration):
    async with TestSessionLocal() as db:
        user = await _seed_rest(db)

        manager, _chunks = await _rest(user, db, "/rest until 07:00")

        assert manager.state.in_game_time == 570
        assert manager.clock_tick_pending is False and manager.clock_settled is False
        assert "You rest for 9 h 30 min." in await _lines(db)
        assert await _lines(db, "user") == ["/rest until 07:00"]
    assert len(narration.prompts) == 1 and "9 h 30 min" in narration.prompts[0]


@pytest.mark.asyncio
async def test_events_run_at_their_own_time_during_the_rest(setup_test_db, narration):
    log = "tw.vars.set('log', (tw.vars.get('log') or []) + [tw.time.elapsed_ticks])"
    async with TestSessionLocal() as db:
        user = await _seed_rest(
            db, scripts=[_script("LATE", "300", log), _script("EARLY", "120", log)]
        )

        manager, _chunks = await _rest(user, db, "/rest 8h")

        assert manager.state.in_game_time == 480
        assert manager.state.entity_states["__script_vars__"]["log"] == [120, 300]


@pytest.mark.asyncio
async def test_a_choice_wakes_the_player_when_it_opens(setup_test_db, narration):
    ask = "tw.dialog.choose('Someone knocks.', ['Open', 'Wait'], on_choice='answer')"
    async with TestSessionLocal() as db:
        user = await _seed_rest(db, scripts=[_script("KNOCK", "130", ask)])

        manager, _chunks = await _rest(user, db, "/rest 8h")

        assert manager.state.in_game_time == 130
        assert "You rest for 2 h 10 min, then something interrupts you." in await _lines(db)
    assert "interrupted the rest" in narration.prompts[0]


@pytest.mark.asyncio
async def test_a_frequent_timer_does_not_run_for_every_minute(setup_test_db, narration):
    count = "def tick(event):\n    tw.vars.set('n', (tw.vars.get('n') or 0) + 1)"
    timer = {"id": "T", "at": 1, "every": 1, "handler": "tick"}
    async with TestSessionLocal() as db:
        user = await _seed_rest(db, states={CLOCK_STATE_KEY: {"timers": [timer]}})
        adventure = await db.get(AdventureTemplate, "adv-enc")
        adventure.original_manifest = {"scripts": [], "init_script": count}
        await db.commit()

        manager, _chunks = await _rest(user, db, "/rest 8h")

        assert manager.state.in_game_time == 480
        assert 1 <= manager.state.entity_states["__script_vars__"]["n"] <= 24


@pytest.mark.asyncio
async def test_routines_catch_up_and_nobody_takes_a_late_leave(setup_test_db, narration):
    async with TestSessionLocal() as db:
        # The baker sleeps in the arena at night and works in the tavern from five on.
        user = await _seed_rest(db, states={ROUTINES_STATE_KEY: {"scene": "ARENA", "npcs": {}}})
        routine = [{"from": "05:00", "to": "14:00", "scene_id": "TAVERN"}]
        db.add(_npc("BAKER", "Baker", metadata_json={"routine": routine}))
        db.add(_npc("GUARD", "Guard", metadata_json={}))
        await db.commit()

        manager, _chunks = await _rest(user, db, "/rest until 07:00")

        assert "scene" not in manager.state.entity_states[ROUTINES_STATE_KEY]
        from backend.engine.turn.npc_routine_flow import prepare_routines

        notes = await prepare_routines(manager, [])
        baker = (
            await db.execute(select(WorldEntity).where(WorldEntity.id == "BAKER"))
        ).scalar_one()
    assert notes == []
    assert baker.current_scene_id == "TAVERN"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kwargs", "command", "expected"),
    [
        ({"clock": False}, "/rest 8h", "cannot be skipped"),
        ({"states": {CLOCK_STATE_KEY: {"paused": True}}}, "/rest 8h", "cannot be skipped"),
        ({}, "/rest 3d", "Name up to 24 hours"),
        ({}, "/rest forever", "Name up to 24 hours"),
        ({"states": {"__pending_dialog__": {"options": ["a"]}}}, "/rest 1h", "open choice"),
    ],
)
async def test_refused_rests_leave_the_clock_alone(
    setup_test_db, narration, kwargs, command, expected
):
    async with TestSessionLocal() as db:
        user = await _seed_rest(db, **kwargs)

        manager, chunks = await _rest(user, db, command)

        assert manager.state.in_game_time == 0
        assert any(expected in line for line in await _lines(db))
    assert narration.prompts == []
    assert any(chunk.startswith("event: final") for chunk in chunks)


@pytest.mark.asyncio
async def test_a_failed_narration_offers_no_second_time_skip(setup_test_db, narration):
    narration.chunk = 'event: error\ndata: {"detail": "no model"}\n\n'
    async with TestSessionLocal() as db:
        user = await _seed_rest(db)

        manager, chunks = await _rest(user, db, "/rest 2h")

        assert manager.state.in_game_time == 120
    assert not any(chunk.startswith("event: error") for chunk in chunks)
    assert any(chunk.startswith("event: final") for chunk in chunks)


@pytest.mark.asyncio
async def test_bare_rest_stays_the_game_masters_short_rest(setup_test_db, monkeypatch):
    seen = []

    async def run(_manager, prompt, *_args, **_kwargs):
        seen.append(prompt)
        yield "event: final\ndata: {}\n\n"

    monkeypatch.setattr(GameTurnManager, "_run_llm_cycle", run)
    async with TestSessionLocal() as db:
        user = await _seed_rest(db)

        manager, chunks = await _rest(user, db, "/rest")

        assert manager.state.in_game_time == 0
        assert [event["ticks"] for event in _rest_events(chunks)] == [0]
    assert seen == ["Take a short rest if it is safe and possible"]


@pytest.mark.asyncio
async def test_the_sheet_tells_the_client_whether_time_can_be_skipped(setup_test_db):
    from backend.engine.sessions.adventure_logic import AdventureLogic

    async with TestSessionLocal() as db:
        user = await _seed_rest(db)
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()

        sheet = await AdventureLogic.build_sheet_snapshot(manager.avatar, manager.state, db)

    assert sheet["can_rest"] is True


# --- the full-screen animation ---------------------------------------------------------------


def _rest_events(chunks):
    return [
        json.loads(chunk.split("data: ", 1)[1])
        for chunk in chunks
        if chunk.startswith("event: rest\n")
    ]


@pytest.mark.asyncio
async def test_the_client_gets_the_time_that_really_passed(setup_test_db, narration):
    ask = "tw.dialog.choose('Someone knocks.', ['Open', 'Wait'], on_choice='answer')"
    async with TestSessionLocal() as db:
        user = await _seed_rest(db, scripts=[_script("KNOCK", "130", ask)])

        _manager, chunks = await _rest(user, db, "/rest 8h")

    (event,) = _rest_events(chunks)
    assert event["ticks"] == 130 and event["duration"] == "2 h 10 min"
    assert event["start_minute"] == 21 * 60 + 30 and event["phase_starts"]["night"] == 1200
    assert event["interrupted"] is True and event["item_name"] is None


@pytest.mark.asyncio
async def test_a_refused_rest_shows_nothing(setup_test_db, narration):
    async with TestSessionLocal() as db:
        user = await _seed_rest(db, clock=False)

        _manager, chunks = await _rest(user, db, "/rest 8h")

    assert _rest_events(chunks) == []
