"""Opening hours and "NPC present" access of exits (docs/specs/exit_access.md)."""

from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.chat_snapshot import build_session_map
from backend.api.routes.adventures.manifest_export import serialize_exit
from backend.core.world_validator import validate_adventure
from backend.engine.blueprint import analyze_blueprint
from backend.engine.blueprint.merge import apply_blueprint
from backend.engine.features.content import content_flags
from backend.engine.interaction.location_context import build_location_context
from backend.engine.manifest_apply.scenes import persist_exits
from backend.engine.rules.exit_access import (
    ACCESS_STATE_KEY,
    Closure,
    ExitGate,
    apply_access_ops,
    normalize_access,
    switch_clock_on_for_hours,
)
from backend.engine.rules.rule_engine import GameEvent
from backend.engine.scripting.context import GameContext
from backend.engine.time.day_clock import DayMoment
from backend.engine.time.day_windows import parse_clock
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.world.world_schemas import WorldExitSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit
from tests.conftest import TestSessionLocal
from tests.test_combat_encounters import SESSION_ID
from tests.test_fast_travel import _no_narration, _seed_world, _system_lines, _travel

HOURS = {"open_hours": [["08:00", "12:00"], ["14:00", "18:00"]], "closed_text": "Shutters down."}
MARA = {"requires_npc_present": "MARA"}


def _at(clock: str, day: int = 10, weekday: int | None = None) -> DayMoment:
    return DayMoment(day, parse_clock(clock) or 0, weekday)


def _exit(access=None, **fields):
    values = {"from_scene_id": "STREET", "to_scene_id": "SHOP", "item_to_unlock": None}
    return SimpleNamespace(access=access, **{**values, **fields})


def _gate(clock="20:00", **fields) -> ExitGate:
    return ExitGate(enabled=True, moment=_at(clock) if clock else None, **fields)


# --- Rules ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("clock", "note"),
    [
        ("08:00", None),
        ("11:59", None),
        ("12:00", "closed, opens 14:00"),
        ("18:00", "closed, opens 08:00"),
        ("03:00", "closed, opens 08:00"),
    ],
)
def test_opening_hours_open_and_close(clock, note):
    closure = _gate(clock).closure(_exit(HOURS))

    assert (closure.note if closure else None) == note


def test_hours_over_midnight_and_weekdays_name_the_opening_day():
    bar = _exit({"open_hours": [["20:00", "02:00"]], "days": ["FRI"]})

    def note(clock, weekday):
        gate = ExitGate(enabled=True, moment=_at(clock, weekday=weekday))
        closure = gate.closure(bar)
        return closure.note if closure else None

    assert note("21:00", 4) is None
    assert note("01:00", 5) is None  # Saturday night still belongs to Friday
    assert note("03:00", 5) == "closed, opens FRI 20:00"
    assert note("21:00", 3) == "closed, opens 20:00"  # tomorrow needs no weekday
    # Without a date no weekday ever matches.
    assert note("21:00", None) == "closed"


def test_the_way_back_is_always_open():
    gate = _gate("20:00")

    assert gate.closure(_exit(HOURS), "STREET") is not None
    assert gate.closure(_exit(HOURS), "SHOP") is None


def test_key_item_opens_a_closed_exit():
    gate = _gate("20:00", item_ids=frozenset({"SHOP_KEY"}))

    assert gate.closure(_exit(HOURS, item_to_unlock="shop_key")) is None
    assert gate.closure(_exit(HOURS)) is not None


@pytest.mark.parametrize(
    ("npc_scenes", "is_open"),
    [
        ({"MARA": "SHOP"}, True),
        ({"MARA": "STREET"}, True),
        ({"MARA": "TAVERN"}, False),
        ({"MARA": ""}, False),
        ({}, True),
    ],
)
def test_required_npc_must_be_on_either_side(npc_scenes, is_open):
    closure = _gate(None, npc_scenes=npc_scenes).closure(_exit(MARA))

    assert (closure is None) is is_open


def test_without_a_clock_or_with_the_module_off_hours_do_nothing():
    assert _gate(None).closure(_exit(HOURS)) is None
    assert ExitGate(moment=_at("20:00")).closure(_exit(HOURS)) is None


def test_script_override_wins_in_its_direction():
    ctx = GameContext()
    ctx.exits.set_access("street", "shop", "open")
    ctx.exits.set_access("SHOP", "STREET", "closed", "The door jams.")
    states: dict = {}
    apply_access_ops(states, ctx.changeset.exit_access_ops)
    gate = _gate("20:00", overrides=states[ACCESS_STATE_KEY])

    assert ctx.changeset.has_changes
    assert gate.closure(_exit(HOURS), "STREET") is None
    assert gate.closure(_exit(HOURS), "SHOP") == Closure("The door jams.")

    apply_access_ops(states, [{"from_scene_id": "STREET", "to_scene_id": "SHOP", "mode": "auto"}])
    assert _gate("20:00", overrides=states[ACCESS_STATE_KEY]).closure(_exit(HOURS)) is not None
    with pytest.raises(ValueError, match="mode must be"):
        ctx.exits.set_access("STREET", "SHOP", "ajar")


def test_normalize_accepts_generated_and_drops_empty_rules():
    generated = {
        "open_hours": [{"from_time": "8:00", "to_time": "18:00"}, {"from_time": "x"}],
        "days": None,
        "requires_npc_present": None,
        "closed_text": " Shut. ",
    }

    assert normalize_access(generated) == {
        "open_hours": [["08:00", "18:00"]],
        "closed_text": "Shut.",
    }
    assert normalize_access({"days": ["SUN"]}) == {
        "open_hours": [["00:00", "00:00"]],
        "days": ["SUN"],
    }
    assert normalize_access({"closed_text": "Shut."}) is None
    assert normalize_access(None) is None


# --- Authoring -----------------------------------------------------------------------------


def test_blueprint_keys_reach_the_manifest_and_switch_the_clock_on():
    text = (
        "[Scene: STREET] Street\n[Scene: SHOP] Shop\n[NPC: MARA] Mara\nin: SHOP\n"
        "[Exit: STREET -> SHOP] a green door\n"
        "open_hours: 08:00-12:00, 14:00-18:00 | days: mon-fri\n"
        "open_while: MARA\nclosed_text: The shutters are down.\n"
    )
    manifest: dict = {"scenes": [{"id": "STREET"}, {"id": "SHOP"}], "exits": []}

    blueprint, _ = analyze_blueprint(text)
    apply_blueprint(manifest, blueprint)
    switch_clock_on_for_hours(manifest)

    assert blueprint.issues == []
    assert manifest["exits"][0]["access"] == {
        "open_hours": [["08:00", "12:00"], ["14:00", "18:00"]],
        "days": ["MON", "TUE", "WED", "THU", "FRI"],
        "requires_npc_present": "MARA",
        "closed_text": "The shutters are down.",
    }
    assert manifest["clock_enabled"] is True


@pytest.mark.parametrize("raw", ["8 to 6", "08:00-18:00 | days: someday", "08:00-18:00 | at: noon"])
def test_blueprint_reports_unreadable_hours(raw):
    text = f"[Scene: A] A\n[Scene: B] B\n[Exit: A -> B] a door\nopen_hours: {raw}\n"

    blueprint, _ = analyze_blueprint(text)

    assert any("open_hours" in issue.message for issue in blueprint.issues)


def test_generated_access_survives_apply_and_export():
    generated = WorldExitSchema(
        from_scene_id="STREET",
        to_scene_id="SHOP",
        label="a green door",
        is_locked=False,
        access={"open_hours": [{"from_time": "08:00", "to_time": "18:00"}]},
    ).model_dump()
    added: list = []

    persist_exits(SimpleNamespace(add=added.append), "tpl", [generated])

    assert serialize_exit(added[0])["access"] == {"open_hours": [["08:00", "18:00"]]}


def test_validator_reports_npc_clock_and_days():
    payload = {
        "adventure": {"clock_enabled": False},
        "scenes": [{"id": "STREET"}, {"id": "SHOP"}],
        "exits": [
            {
                "id": "e1",
                "from_scene_id": "STREET",
                "to_scene_id": "SHOP",
                "access": {**HOURS, "days": ["SUN"], "requires_npc_present": "NOBODY"},
            }
        ],
    }

    codes = {finding.code for finding in validate_adventure(payload)}

    assert {
        "exit_access_unknown_npc",
        "exit_hours_without_clock",
        "exit_days_without_date",
    } <= codes


def test_feature_module_follows_the_content():
    assert content_flags({}, [], [], [{"access": HOURS}])["exit_access"] is True
    assert content_flags({}, [], [], [{"access": None}])["exit_access"] is False


def test_prompt_names_the_opening_time_and_the_closed_text():
    row = _exit(HOURS, label="a green door", is_locked=False, lock_description=None)
    row.closure = _gate("20:00").closure(row)
    scene = SimpleNamespace(id="STREET", label="Street", description="d", decorative_objects=[])

    concise = build_location_context(scene, [], [row], "concise")
    full = build_location_context(scene, [], [row], "full")

    assert "[CLOSED, OPENS 08:00]" in concise
    assert "[CLOSED, OPENS 08:00] (Shutters down.)" in full


# --- Session -------------------------------------------------------------------------------


async def _seed_shop(db, *, exit_id="x1", access=None, start_time="20:00", **kwargs):
    user = await _seed_world(db, **kwargs)
    adv = await db.get(AdventureTemplate, "adv-enc")
    adv.clock_enabled = True
    adv.time_config = {"start_time": start_time}
    (await db.get(WorldExit, exit_id)).access = access or HOURS
    await db.commit()
    return user


@pytest.mark.asyncio
@pytest.mark.parametrize(("start_time", "arrives"), [("20:00", "START"), ("09:00", "ROAD")])
async def test_traversal_respects_the_hours(setup_test_db, monkeypatch, start_time, arrives):
    monkeypatch.setattr("backend.engine.turn.turn_interactions.narrate_arrival", _no_narration)
    async with TestSessionLocal() as db:
        user = await _seed_shop(db, start_time=start_time)

        manager, chunks = await _travel(user, db, "/traverse_exit x1")

        assert manager.state.current_scene_id == arrives
        assert any("Shutters down." in chunk for chunk in chunks) is (arrives == "START")


@pytest.mark.asyncio
async def test_gm_scene_change_becomes_a_violation(setup_test_db):
    async with TestSessionLocal() as db:
        user = await _seed_shop(db)
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()
        event = GameEvent(new_scene_id="ROAD", earned_award_keys=["SHOPPER"])

        reasons = await manager._enforce_exit_unlock_guardrails(event, "I walk in")

        assert reasons == ["Shutters down."]
        assert event.new_scene_id is None and event.earned_award_keys == []
        assert (await db.get(WorldExit, "x1")).is_locked is False


@pytest.mark.asyncio
async def test_npc_position_of_the_session_decides(setup_test_db):
    async with TestSessionLocal() as db:
        user = await _seed_shop(db, access=MARA)
        db.add(
            WorldEntity(id="MARA", session_id=SESSION_ID, entity_type="NPC", name="Mara",
                        description="d", current_scene_id="ROAD")
        )  # fmt: skip
        await db.commit()
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()
        at_work = GameEvent(new_scene_id="ROAD")
        gone = GameEvent(new_scene_id="ROAD")

        first = await manager._enforce_exit_unlock_guardrails(at_work, "I walk in")
        manager.state.entity_states = {
            **manager.state.entity_states,
            "MARA": {"current_scene_id": "TOWN"},
        }
        second = await manager._enforce_exit_unlock_guardrails(gone, "I walk in")

        assert first == [] and at_work.new_scene_id == "ROAD"
        assert second == ["It is closed."] and gone.new_scene_id is None


@pytest.mark.asyncio
async def test_fast_travel_needs_an_open_route_and_stops_at_a_door_closed_meanwhile(
    setup_test_db, monkeypatch
):
    monkeypatch.setattr("backend.engine.turn.fast_travel.narrate_arrival", _no_narration)
    async with TestSessionLocal() as db:
        # Open at departure (17:30), closed after the first hour on the road.
        user = await _seed_shop(db, exit_id="x2", start_time="17:30")

        manager, _chunks = await _travel(user, db, "/fast_travel Town")

        assert manager.state.current_scene_id == "ROAD"
        assert any("Shutters down." in line for line in await _system_lines(db))

        manager, _chunks = await _travel(user, db, "/fast_travel Town")

        assert manager.state.current_scene_id == "ROAD"
        assert "No open way there is known." in await _system_lines(db)


@pytest.mark.asyncio
async def test_map_edges_say_what_is_closed_without_storing_it(setup_test_db):
    async with TestSessionLocal() as db:
        user = await _seed_shop(db)
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()

        data = await build_session_map(db, manager.state)

        edges = {edge["id"]: edge["closed"] for edge in data["edges"]}
        assert edges == {
            "x1": {"from": "START", "text": "Shutters down.", "opens_at": "08:00", "opens_day": ""},
            "x2": None,
        }


@pytest.mark.asyncio
async def test_switched_off_module_keeps_exits_open(setup_test_db):
    async with TestSessionLocal() as db:
        user = await _seed_shop(db)
        (await db.get(AdventureTemplate, "adv-enc")).features = {"exit_access": "off"}
        await db.commit()
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()
        event = GameEvent(new_scene_id="ROAD")

        assert await manager._enforce_exit_unlock_guardrails(event, "I walk in") == []
        assert event.new_scene_id == "ROAD"
