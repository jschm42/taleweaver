"""Items that let time pass or turn it back, and the adventure's resting rules."""

import pytest

from backend.engine.rules.clock_rewind import rewind_session
from backend.engine.rules.game_clock import CLOCK_STATE_KEY
from backend.engine.rules.resting import (
    SkipClock,
    chosen_skip,
    normalize_time_skip,
    parse_skip,
    rest_settings,
    time_skip_view,
)
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.time.day_clock import DayMoment
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal
from tests.test_combat_encounters import SESSION_ID
from tests.test_rest import _lines, _rest, _rest_events, _seed_rest, narration  # noqa: F401

NIGHT = SkipClock(DayMoment(day=3, minute=21 * 60 + 30), "relative", {})
BED = {"options": [{"label": "Sleep for 6 hours", "duration": "6h"}, "until morning"]}
HOURGLASS = {
    "options": [{"label": "Turn it over", "duration": "-2h"}],
    "free_choice": True,
    "min_duration": "-12h",
    "max_duration": "12h",
}


# --- durations and settings ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("6h", 360),
        ("until 07:00", 570),
        ("-2h", -120),
        ("- 30m", -30),
        ("-90t", -90),
        ("back to 20:30", -60),
        ("back to 21:30", -1440),
        ("back to 22:00", -1410),
        ("3d", 4320),
        ("0", None),
        ("90d", None),
        ("back to work", None),
        ("", None),
    ],
)
def test_an_items_duration_may_go_back(raw, expected):
    assert parse_skip(raw, NIGHT) == expected


def test_normalizing_keeps_only_usable_options():
    block = normalize_time_skip({"options": ["6h", {"label": "No time"}, 7], "free_choice": 1})
    assert block["options"] == [{"label": "6h", "duration": "6h"}]
    assert block["free_choice"] is False and block["effects"] is None


def test_the_player_gets_only_what_is_offered():
    bed, glass = normalize_time_skip(BED), normalize_time_skip(HOURGLASS)
    assert chosen_skip(bed, " 6H ", NIGHT) == (360, "Sleep for 6 hours")
    assert chosen_skip(bed, "5h", NIGHT) == (None, None)
    assert chosen_skip(glass, "-90m", NIGHT) == (-90, None)
    assert chosen_skip(glass, "13h", NIGHT) == (None, None)


def test_the_client_gets_durations_in_ticks():
    item = {"item_type": "TIME_SKIP", "metadata_json": {"time_skip": HOURGLASS}}
    view = time_skip_view(item, NIGHT)
    assert view["options"][0]["ticks"] == -120
    assert view["free"] == {"min": -720, "max": 720, "step": 60}
    assert time_skip_view({"item_type": "KEY"}, NIGHT) is None


def test_resting_works_as_before_without_settings():
    settings = rest_settings({})
    assert settings.enabled and settings.command_enabled and settings.effects is None


# --- turning the clock back --------------------------------------------------------------------


def test_rewinding_keeps_what_is_bound_to_the_clock():
    from types import SimpleNamespace

    poison = {"effect_id": "P", "applied_at_tick": 100, "next_tick_at": 310, "expires_at_tick": 400}
    timers = [
        {"id": "BELL", "at": 360, "every": 60, "handler": "h"},
        {"id": "ONCE", "at": 500, "handler": "h"},
    ]
    state = SimpleNamespace(
        in_game_time=300,
        entity_states={CLOCK_STATE_KEY: {"timers": timers}, "ORC": {"status_effects": [poison]}},
    )
    avatar = SimpleNamespace(status_effects=[poison])

    assert rewind_session(state, avatar, 130) == 130

    assert state.in_game_time == 170
    assert [t["at"] for t in state.entity_states[CLOCK_STATE_KEY]["timers"]] == [180, 500]
    assert avatar.status_effects[0]["expires_at_tick"] == 270
    assert state.entity_states["ORC"]["status_effects"][0]["next_tick_at"] == 180
    assert rewind_session(state, avatar, 999) == 170 and state.in_game_time == 0


# --- in the game ---------------------------------------------------------------------------------


def _item(time_skip, **extra):
    fields = {
        "id": "BED",
        "name": "Old Bed",
        "current_scene_id": "ARENA",
        "is_hidden": False,
        "is_in_inventory": False,
        "metadata_json": {"time_skip": time_skip, **extra.pop("metadata", {})},
        **extra,
    }
    return WorldEntity(
        session_id=SESSION_ID,
        entity_type="OBJECT",
        item_type="TIME_SKIP",
        description="x",
        **fields,
    )


async def _seed_item(db, item, *, resting=None, now=0, scripts=(), catalog=(), **kwargs):
    user = await _seed_rest(db, scripts=scripts, **kwargs)
    adventure = await db.get(AdventureTemplate, "adv-enc")
    adventure.time_config = {"start_time": "21:30", "resting": resting or {}}
    adventure.status_effects = list(catalog)
    db.add(item)
    manager = GameTurnManager(db, SESSION_ID, user)
    await manager.initialize()
    manager.state.in_game_time = now
    await db.commit()
    return user


@pytest.mark.asyncio
async def test_a_bed_heals_by_the_time_slept_and_runs_on_rest(setup_test_db, narration):  # noqa: F811
    note = "tw.vars.set('rest', [rest['minutes'], rest['item_id'], rest['label']])"
    effects = {"hp_per_hour": 10, "apply_status_effects": ["rested"]}
    catalog = [{"id": "RESTED", "name": "Rested", "category": "buff"}]
    async with TestSessionLocal() as db:
        user = await _seed_item(
            db,
            _item(BED),
            resting={"effects": effects},
            scripts=[{"id": "R", "trigger": "on_rest", "target_id": "BED", "code": note}],
            catalog=catalog,
            hp=20,
        )

        manager, _chunks = await _rest(user, db, "/time_skip BED | 6h")

        assert manager.state.in_game_time == 360
        assert manager.avatar.hp == 80
        assert [e["effect_id"] for e in manager.avatar.status_effects] == ["RESTED"]
        assert manager.state.entity_states["__script_vars__"]["rest"] == [
            360,
            "BED",
            "Sleep for 6 hours",
        ]
        assert "Old Bed: 6 h pass. +60 HP" in await _lines(db)
    assert 'chose "Sleep for 6 hours"' in narration.prompts[0]


@pytest.mark.asyncio
async def test_an_hourglass_turns_the_clock_back_and_heals_nobody(setup_test_db, narration):  # noqa: F811
    async with TestSessionLocal() as db:
        user = await _seed_item(
            db, _item(HOURGLASS), resting={"effects": {"hp_per_hour": 50}}, now=300, hp=20
        )

        manager, chunks = await _rest(user, db, "/time_skip old bed | -2h")

        assert manager.state.in_game_time == 180
        assert manager.avatar.hp == 20
        assert "Old Bed: time turns back by 2 h." in await _lines(db)
        (event,) = _rest_events(chunks)
        assert event["ticks"] == -120 and event["item_name"] == "Old Bed"
    assert "runs backwards" in narration.prompts[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("item", "kwargs", "command", "expected"),
    [
        (_item, {}, "/time_skip BED | 5h", "not on offer"),
        (_item, {}, "/time_skip SOFA | 6h", "nothing like that"),
        (_item, {"resting": {"enabled": False}}, "/time_skip BED | 6h", "not possible"),
        (_item, {"resting": {"command_enabled": False}}, "/rest 2h", "simply rest anywhere"),
        (_item, {"resting": {"command_enabled": False}}, "/rest", "simply rest anywhere"),
        (_item, {"resting": {"max_duration": "4h"}}, "/rest 5h", "Name up to 4 h"),
        (_item, {"states": {CLOCK_STATE_KEY: {"paused": True}}}, "/time_skip BED | 6h", "still"),
        (lambda b: _item(b, current_scene_id="TAVERN"), {}, "/time_skip BED | 6h", "nothing like"),
        (lambda b: _item(b, is_hidden=True), {}, "/time_skip BED | 6h", "nothing like that"),
        (
            lambda b: _item(b, metadata={"resource": {"current": 0, "max": 1, "cost_per_use": 1}}),
            {},
            "/time_skip BED | 6h",
            "",
        ),
    ],
)
async def test_refused_time_skips_change_nothing(
    setup_test_db,
    narration,  # noqa: F811
    item,
    kwargs,
    command,
    expected,
):
    async with TestSessionLocal() as db:
        user = await _seed_item(db, item(BED), **kwargs)

        manager, chunks = await _rest(user, db, command)

        assert manager.state.in_game_time == 0
        lines = await _lines(db)
        assert lines and expected in lines[-1]
    assert narration.prompts == []
    assert any(chunk.startswith("event: final") for chunk in chunks)


@pytest.mark.asyncio
async def test_time_cannot_go_back_before_the_story(setup_test_db, narration):  # noqa: F811
    async with TestSessionLocal() as db:
        user = await _seed_item(db, _item(HOURGLASS))

        manager, _chunks = await _rest(user, db, "/time_skip BED | -2h")

        assert manager.state.in_game_time == 0
        assert "Time cannot go back any further." in await _lines(db)


@pytest.mark.asyncio
async def test_the_client_learns_what_the_item_offers(setup_test_db):
    async with TestSessionLocal() as db:
        user = await _seed_item(db, _item(BED), resting={"command_enabled": False})
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()

        entities = await AdventureLogic.build_session_entities(db, manager.state)
        sheet = await AdventureLogic.build_sheet_snapshot(manager.avatar, manager.state, db)

    bed = next(entity for entity in entities if entity["id"] == "BED")
    assert [option["ticks"] for option in bed["time_skip"]["options"]] == [360, 570]
    assert bed["time_skip"]["free"] is None
    assert sheet["can_rest"] is False and sheet["rest_range"] == {
        "min": 1,
        "max": 1440,
        "unit_ticks": 60,
    }
