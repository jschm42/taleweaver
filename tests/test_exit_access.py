"""Opening hours of exits: rules, every way through an exit, lists, scripts and authoring."""

from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.chat_snapshot import build_session_map
from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest, ExitCreateRequest
from backend.core.world_validator import validate_adventure
from backend.engine.agent.agent_actions import execute_agent_action
from backend.engine.agent.agent_known_map import load_known_map
from backend.engine.blueprint import analyze_blueprint
from backend.engine.blueprint.merge import apply_blueprint
from backend.engine.features.content import content_flags
from backend.engine.interaction.location_context import build_location_context
from backend.engine.rules.exit_access import (
    ACCESS_STATE_KEY,
    access_override,
    apply_exit_access_ops,
    closed_by_hours,
    normalize_access,
    rename_access_npc,
    switch_clock_on_for_hours,
)
from backend.engine.rules.npc_routines import parse_clock
from backend.engine.rules.rule_engine import ExitUpdate, GameEvent
from backend.engine.scripting import GameContext
from backend.engine.time.day_clock import DayMoment
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.world.world_access_schema import ExitAccessSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit
from tests.conftest import TestSessionLocal
from tests.test_combat_encounters import SESSION_ID
from tests.test_fast_travel import _no_narration, _seed_world, _state, _travel

DAY_SHOP = {"open_hours": [["09:00", "12:00"], ["14:00", "18:00"]], "closed_text": "Shutters down."}
NIGHT_CLUB = {"open_hours": [["22:00", "04:00"]]}


def _at(clock: str, weekday: int | None = None) -> DayMoment:
    return DayMoment(10, parse_clock(clock) or 0, weekday)


# --- Rules ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("access", "moment", "note"),
    [
        (DAY_SHOP, _at("09:00"), None),
        (DAY_SHOP, _at("08:59"), "closed, opens 09:00"),
        (DAY_SHOP, _at("12:00"), "closed, opens 14:00"),
        (DAY_SHOP, _at("18:00"), "closed, opens 09:00"),
        (NIGHT_CLUB, _at("03:59"), None),
        (NIGHT_CLUB, _at("04:00"), "closed, opens 22:00"),
        ({**DAY_SHOP, "days": ["MON"]}, _at("10:00", weekday=0), None),
        ({**DAY_SHOP, "days": ["MON"]}, _at("10:00", weekday=4), "closed, opens Mon 09:00"),
        ({**DAY_SHOP, "days": ["MON"]}, _at("10:00"), None),
        (DAY_SHOP, None, None),
    ],
)
def test_open_hours(access, moment, note):
    # Act
    closed = closed_by_hours(access, moment)

    # Assert
    assert (closed.note if closed else None) == note


def test_closed_text_names_the_next_opening():
    # Act / Assert
    assert closed_by_hours(DAY_SHOP, _at("13:00")).text == "Shutters down. It opens at 14:00."


def test_normalize_access_reads_every_form_and_drops_empty_rules():
    # Arrange
    schema = ExitAccessSchema(
        open_hours=[{"from_time": "08:00", "to_time": "18:00"}],
        days=["MON"],
        requires_npc_present="baker",
    ).model_dump()

    # Act
    stored = normalize_access(schema)

    # Assert
    assert stored == {
        "open_hours": [["08:00", "18:00"]],
        "days": ["MON"],
        "requires_npc_present": "BAKER",
    }
    assert normalize_access(stored) == stored
    assert normalize_access({"open_hours": ["8:00-18:00"]}) == {"open_hours": [["08:00", "18:00"]]}
    assert normalize_access({"closed_text": "x", "open_hours": [["noon", "1"]]}) is None
    assert normalize_access({}) is None
    assert rename_access_npc(stored, "BAKER", "MARA")["requires_npc_present"] == "MARA"
    assert rename_access_npc(stored, "GERD", "MARA") is None


def test_script_override_is_recorded_replayed_and_taken_back():
    # Arrange
    ctx = GameContext()
    states: dict = {}

    # Act
    ctx.exits.set_access("START", "SHOP", "closed", "A strike.")
    recorded = ctx.changeset.has_changes
    apply_exit_access_ops(states, ctx.changeset.exit_access_ops)
    closed = access_override(states, "START:SHOP")
    ctx.exits.set_access("START", "SHOP", "auto")
    apply_exit_access_ops(states, ctx.changeset.exit_access_ops)

    # Assert
    assert recorded and closed == {"mode": "closed", "text": "A strike."}
    assert states[ACCESS_STATE_KEY] == {}
    with pytest.raises(ValueError, match="mode"):
        ctx.exits.set_access("START", "SHOP", "ajar")


# --- Session -------------------------------------------------------------------------------


async def _seed_shop(db, access, *, now=0, clock=True, features=None, states=None, **exit_fields):
    """START -> ROAD carries the rule; the adventure starts at 08:00."""
    user = await _seed_world(db, states=states)
    adventure = await db.get(AdventureTemplate, "adv-enc")
    adventure.clock_enabled = clock
    adventure.features = features
    (await _state(db)).in_game_time = now
    way = await db.get(WorldExit, "x1")
    way.access = access
    for key, value in exit_fields.items():
        setattr(way, key, value)
    await db.commit()
    return user


@pytest.mark.parametrize(
    ("setup", "arrives"),
    [
        ({"access": DAY_SHOP}, False),
        ({"access": DAY_SHOP, "now": 60}, True),
        ({"access": DAY_SHOP, "clock": False}, True),
        ({"access": DAY_SHOP, "features": {"exit_access": "off"}}, True),
        ({"access": DAY_SHOP, "states": {ACCESS_STATE_KEY: {"START:ROAD": {"mode": "open"}}}}, True),
        ({"access": None, "states": {ACCESS_STATE_KEY: {"START:ROAD": {"mode": "closed"}}}}, False),
        ({"access": {"requires_npc_present": "NOBODY"}, "clock": False}, False),
    ],
)  # fmt: skip
async def test_traverse_exit_respects_the_rule(setup_test_db, monkeypatch, setup, arrives):
    monkeypatch.setattr("backend.engine.turn.turn_interactions.narrate_arrival", _no_narration)
    async with TestSessionLocal() as db:
        # Arrange
        user = await _seed_shop(db, **setup)

        # Act
        manager, chunks = await _travel(user, db, "/traverse_exit x1")

    # Assert
    assert manager.state.current_scene_id == ("ROAD" if arrives else "START")
    if setup["access"] is DAY_SHOP and not arrives:
        assert any("Shutters down. It opens at 09:00." in chunk for chunk in chunks)


async def test_nobody_is_locked_in_and_a_carried_key_opens(setup_test_db, monkeypatch):
    monkeypatch.setattr("backend.engine.turn.turn_interactions.narrate_arrival", _no_narration)
    async with TestSessionLocal() as db:
        # Arrange
        user = await _seed_shop(db, DAY_SHOP, item_to_unlock="SHOP_KEY", travel_minutes=None)
        state = await _state(db)
        state.current_scene_id = "ROAD"
        await db.commit()

        # Act: out of the closed shop, then back in with the key only
        manager, _ = await _travel(user, db, "/traverse_exit x1")
        outside = manager.state.current_scene_id
        manager, _ = await _travel(user, db, "/traverse_exit x1")
        without_key = manager.state.current_scene_id
        manager.avatar.inventory = [{"id": "SHOP_KEY", "name": "Shop key"}]
        await db.commit()
        manager, _ = await _travel(user, db, "/traverse_exit x1")

    # Assert
    assert (outside, without_key) == ("START", "START")
    assert manager.state.current_scene_id == "ROAD"


@pytest.mark.parametrize(
    ("npc_scene", "entry", "is_open"),
    [
        ("ROAD", {}, True),
        ("START", {}, True),
        ("TOWN", {}, False),
        ("TOWN", {"current_scene_id": "ROAD"}, True),
        ("ROAD", {"is_hidden": True}, False),
        ("ROAD", {"is_defeated": True}, False),
    ],
)
async def test_npc_present_uses_the_session_position(setup_test_db, npc_scene, entry, is_open):
    async with TestSessionLocal() as db:
        # Arrange
        await _seed_shop(db, {"requires_npc_present": "BAKER"}, states={"BAKER": entry})
        db.add(WorldEntity(id="BAKER", session_id=SESSION_ID, entity_type="NPC", name="Baker",
                           description="d", current_scene_id=npc_scene))  # fmt: skip
        await db.commit()

        # Act
        map_dict = await build_session_map(db, await _state(db))

    # Assert
    edge = next(e for e in map_dict["edges"] if {e["from"], e["to"]} == {"START", "ROAD"})
    assert (edge["closed"], edge["closed_from"]) == (
        (None, None) if is_open else ("closed", "START")
    )


async def _guarded(db, user, event):
    manager = GameTurnManager(db, SESSION_ID, user)
    await manager.initialize()
    reasons = await manager._enforce_exit_unlock_guardrails(event, "I walk into the shop")
    return event, reasons


async def test_gm_move_through_a_closed_exit_is_a_violation(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        user = await _seed_shop(db, DAY_SHOP)

        # Act
        event, reasons = await _guarded(db, user, GameEvent(new_scene_id="ROAD"))

        # Assert: blocked, but not turned into a lock
        assert event.new_scene_id is None and not event.updated_exits
        assert reasons == ["Shutters down. It opens at 09:00."]

        # Act: a second way that is open lets the player in, a locked one does not
        back_door = WorldExit(id="x9", session_id=SESSION_ID, from_scene_id="START",
                              to_scene_id="ROAD", label="a back door", is_locked=True,
                              code_to_unlock="4711")  # fmt: skip
        db.add(back_door)
        await db.commit()
        locked, _ = await _guarded(db, user, GameEvent(new_scene_id="ROAD"))
        unlock = ExitUpdate(from_scene_id="START", to_scene_id="ROAD", is_locked=False)
        back_door.is_locked = False
        await db.commit()
        opened, reasons = await _guarded(
            db, user, GameEvent(new_scene_id="ROAD", updated_exits=[unlock])
        )

    # Assert
    assert locked.new_scene_id is None
    assert opened.new_scene_id == "ROAD" and reasons == []


async def test_fast_travel_avoids_closed_ways_and_stops_when_one_closes(setup_test_db, monkeypatch):
    monkeypatch.setattr("backend.engine.turn.fast_travel.narrate_arrival", _no_narration)
    async with TestSessionLocal() as db:
        # Arrange: ROAD -> TOWN closes at 08:30, the way to ROAD takes an hour
        user = await _seed_shop(db, None)
        (await db.get(WorldExit, "x2")).access = {"open_hours": [["06:00", "08:30"]]}
        await db.commit()

        # Act
        manager, _ = await _travel(user, db, "/fast_travel Town")
        stopped_at = manager.state.current_scene_id
        known = await load_known_map(db, SESSION_ID, manager.state)

    # Assert
    assert stopped_at == "ROAD"
    way = next(e for e in known.exits["ROAD"] if e.target == "TOWN")
    back = next(e for e in known.exits["TOWN"] if e.target == "ROAD")
    assert way.locked and way.closed == "closed, opens 06:00"
    assert not back.locked and back.closed == ""


async def test_play_agent_is_told_that_the_exit_is_closed(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        user = await _seed_shop(db, DAY_SHOP)
        manager = GameTurnManager(db, SESSION_ID, user)
        await manager.initialize()

        # Act
        outcome = await execute_agent_action(manager, "/go a gate")

    # Assert
    assert outcome.turn_command is None
    assert "closed, opens 09:00" in outcome.message


@pytest.mark.parametrize("detail", ["full", "concise"])
def test_prompt_shows_the_closed_state(detail):
    # Arrange
    scene = SimpleNamespace(id="S", label="Street", description="d", decorative_objects=[])
    way = SimpleNamespace(label="a door", to_scene_id="SHOP", is_locked=False, lock_description="",
                          closed_note="closed, opens 09:00")  # fmt: skip

    # Act
    text = build_location_context(scene, [], [way], detail_level=detail)

    # Assert
    assert "[CLOSED, OPENS 09:00]" in text and "[OPEN]" not in text


# --- Authoring -----------------------------------------------------------------------------


def test_blueprint_reaches_the_manifest():
    # Arrange
    text = (
        "[Scene: STREET] Street\nBusy.\n[Scene: SHOP] Shop\nSmall.\n[NPC: MARA] Mara\nin: SHOP\n"
        "[Exit: STREET -> SHOP] a glass door\nopen_hours: 08:00-12:00, 14:00-18:00\n"
        "open_days: mon-sat\nopen_with: MARA\nclosed_text: The shutters are down.\n"
    )

    # Act
    blueprint, _ = analyze_blueprint(text)
    manifest: dict = {"scenes": [{"id": "STREET"}, {"id": "SHOP"}], "npcs": [], "exits": []}
    apply_blueprint(manifest, blueprint)
    bad, _ = analyze_blueprint(text.replace("08:00-12:00, ", "morning, "))

    # Assert
    assert blueprint.issues == []
    assert normalize_access(manifest["exits"][0]["access"]) == {
        "open_hours": [["08:00", "12:00"], ["14:00", "18:00"]],
        "days": ["MON", "TUE", "WED", "THU", "FRI", "SAT"],
        "requires_npc_present": "MARA",
        "closed_text": "The shutters are down.",
    }
    assert any("08:00-12:00" in issue.message for issue in bad.issues)


def test_generation_module_and_editor_requests_know_the_field():
    # Arrange
    manifest = {"exits": [{"access": DAY_SHOP}]}
    plain = {"exits": [{"access": {"requires_npc_present": "MARA"}}]}

    # Act
    switch_clock_on_for_hours(manifest)
    switch_clock_on_for_hours(plain)

    # Assert
    assert manifest["clock_enabled"] is True and "clock_enabled" not in plain
    assert content_flags({}, [], [], [{"access": DAY_SHOP}])["exit_access"] is True
    assert content_flags({}, [], [])["exit_access"] is False
    assert EntityUpdateRequest(target_type="exit", target_id="x", access=DAY_SHOP).access
    assert ExitCreateRequest(from_scene_id="A", label="door", access=DAY_SHOP).access


def test_validator_checks_npc_clock_and_days():
    # Arrange
    def codes(adventure, access):
        payload = {
            "adventure": adventure,
            "scenes": [{"id": "A"}, {"id": "B"}],
            "npcs": [{"id": "MARA", "entity_type": "NPC", "current_scene_id": "A"}],
            "exits": [{"id": "e", "from_scene_id": "A", "to_scene_id": "B", "access": access}],
        }
        return {f.code for f in validate_adventure(payload) if f.code.startswith("exit_")}

    monday = {**DAY_SHOP, "days": ["MON"]}
    clock = {"clock_enabled": True}

    # Act / Assert
    assert "exit_access_unknown_npc" in codes(clock, {"requires_npc_present": "GERD"})
    assert "exit_access_unknown_npc" not in codes(clock, {"requires_npc_present": "MARA"})
    assert "exit_hours_without_clock" in codes({}, DAY_SHOP)
    assert "exit_days_without_date" in codes(clock, monday)
    assert "exit_days_without_date" not in codes(
        {**clock, "time_config": {"start_date": "2026-12-25"}}, monday
    )
