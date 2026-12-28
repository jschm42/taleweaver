"""NPC daily routines: windows, turn flow, prompt block, script API, authoring and checks."""

from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.npc_routines import (
    check_routine_clock,
    check_routine_days,
    check_routine_scenes,
)
from backend.engine.blueprint import analyze_blueprint
from backend.engine.features.content import content_flags
from backend.engine.features.rules import are_routines_enabled
from backend.engine.manifest_apply.npcs import npc_metadata
from backend.engine.rules.npc_routine_prompt import routines_prompt_block
from backend.engine.rules.npc_routines import (
    ROUTINES_STATE_KEY,
    apply_routine_ops,
    due_location,
    normalize_routine,
    parse_clock,
    parse_days,
    read_routines,
    store_routine_fields,
    switch_clock_on_for_routines,
)
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.npc_routine_proxy import until_tick
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.time.adapter import format_ticks
from backend.engine.time.day_clock import DayMoment, day_moment
from backend.engine.turn import npc_routine_flow as flow
from backend.engine.world.world_schemas import SequenceSchema, WorldNPCSchema

WORK = {"from": "08:00", "to": "18:00", "scene_id": "BAKERY", "activity": "kneading dough"}
NIGHT = {"from": "22:00", "to": "07:00", "scene_id": "HOME", "activity": "sleeping"}
ROUTINE = [WORK, NIGHT]


def _at(clock: str, day: int = 10, weekday: int | None = None) -> DayMoment:
    return DayMoment(day, parse_clock(clock) or 0, weekday)


# --- Windows -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("clock", "scene"),
    [
        ("08:00", "BAKERY"),
        ("17:59", "BAKERY"),
        ("18:00", "MARKET"),
        ("22:00", "HOME"),
        ("03:00", "HOME"),
        ("07:00", "MARKET"),
    ],
)
def test_due_location_uses_open_window_or_home(clock, scene):
    # Act / Assert
    assert due_location(ROUTINE, "MARKET", _at(clock)).scene_id == scene


def test_first_matching_window_wins_and_night_window_belongs_to_its_start_day():
    # Arrange: Friday = 4, Saturday = 5
    party = {"from": "22:00", "to": "03:00", "scene_id": "CLUB", "days": ["FRI"]}
    routine = normalize_routine([party, NIGHT])

    # Act / Assert
    assert due_location(routine, "X", _at("23:00", weekday=4)).scene_id == "CLUB"
    assert due_location(routine, "X", _at("02:00", weekday=5)).scene_id == "CLUB"
    assert due_location(routine, "X", _at("02:00", weekday=4)).scene_id == "HOME"
    # Without a weekday the restricted window never applies.
    assert due_location(routine, "X", _at("23:00")).scene_id == "HOME"


def test_key_only_changes_at_window_borders():
    # Act
    keys = [due_location(ROUTINE, "X", _at(c)).key for c in ("09:00", "17:00", "18:30", "21:00")]
    next_day = due_location(ROUTINE, "X", _at("09:00", day=11)).key

    # Assert
    assert keys[0] == keys[1] != keys[2] == keys[3]
    assert next_day != keys[0]


@pytest.mark.parametrize(
    ("raw", "days"),
    [
        ("mon-fri", ["MON", "TUE", "WED", "THU", "FRI"]),
        ("weekend", ["SAT", "SUN"]),
        ("sat-mon", ["MON", "SAT", "SUN"]),
        (["Monday", "wed"], ["MON", "WED"]),
        ("daily", []),
        ("someday", []),
    ],
)
def test_parse_days(raw, days):
    assert parse_days(raw) == days


def test_normalize_drops_unusable_windows_and_reads_schema_names():
    # Act
    routine = normalize_routine(
        [
            {"from_time": "8:00", "to_time": "24:00", "scene_id": " BAR ", "outfit": None},
            {"from": "25:00", "to": "26:00", "scene_id": "BAR"},
            {"from": "08:00", "to": "09:00"},
            "nonsense",
        ]
    )

    # Assert
    assert routine == [{"from": "08:00", "to": "00:00", "scene_id": "BAR"}]


# --- Calendar ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "config",
    [{}, {"start_time": "22:30"}, {"start_datetime": "2026-12-25T23:10:00"}, {"initial_ticks": 95}],
)
def test_day_moment_agrees_with_the_displayed_clock(config):
    # Act: the editor stores the same clock as "relative"
    moment = day_moment(125, "calendar", config)
    assert day_moment(125, "relative", config) == moment

    # Assert
    shown = format_ticks(125, "calendar", config)[-5:]
    assert f"{moment.minute // 60:02d}:{moment.minute % 60:02d}" == shown


def test_weekday_needs_a_real_date_and_units_have_no_days():
    # Arrange: the session resolves start_time-only adventures to a placeholder date.
    placeholder = "2026-01-01T09:00:00"

    # Act / Assert: 2026-12-25 is a Friday
    assert day_moment(0, "calendar", {"start_date": "2026-12-25"}, "2026-12-25T08:00").weekday == 4
    assert day_moment(0, "calendar", {"start_time": "09:00"}, placeholder).weekday is None
    assert day_moment(0, "custom_units", {}) is None


# --- Turn flow -----------------------------------------------------------------------------


def _npc(npc_id: str = "MARA", scene: str = "MARKET", **metadata) -> SimpleNamespace:
    return SimpleNamespace(
        id=npc_id,
        name=npc_id.title(),
        entity_type="NPC",
        is_hidden=False,
        current_scene_id=scene,
        spatial_position=None,
        metadata_json={"routine": ROUTINE, **metadata},
    )


class _Manager:
    """Starts at 07:55 with the player in PLAZA (elapsed 0 = 07:55)."""

    def __init__(self, npcs, scene="PLAZA", **adventure):
        self.adventure = SimpleNamespace(
            clock_enabled=True,
            features=None,
            sequences=[],
            sequence_progression_mode="linear",
            **adventure,
        )
        self.state = SimpleNamespace(
            entity_states={},
            current_scene_id=scene,
            in_game_time=0,
            time_system="calendar",
            time_config={"start_time": "07:55"},
            start_datetime=None,
            session_id="S",
            active_sequence_id=None,
        )
        self.npcs = npcs
        self.combat = False

    def _has_combat_phase(self):
        return self.combat

    def scene_of(self, npc_id="MARA"):
        entry = self.state.entity_states.get(npc_id) or {}
        return entry.get("current_scene_id")


@pytest.fixture(autouse=True)
def _world(monkeypatch):
    async def rows(manager):
        return manager.npcs

    async def labels(_manager):
        return {s: s.title() for s in ("PLAZA", "MARKET", "BAKERY", "HOME")}

    monkeypatch.setattr(flow, "_routine_rows", rows)
    monkeypatch.setattr(flow, "_scene_labels", labels)


@pytest.mark.asyncio
async def test_unseen_npc_moves_with_the_clock_without_a_note():
    # Arrange
    manager = _Manager([_npc()])
    await flow.prepare_routines(manager, [])

    # Act
    manager.state.in_game_time = 10
    await flow.settle_routines(manager)

    # Assert
    assert manager.scene_of() == "BAKERY"


@pytest.mark.asyncio
async def test_present_npc_is_announced_and_leaves_after_the_narration():
    # Arrange: the player already is in Mara's scene.
    manager = _Manager([_npc()], scene="MARKET")
    await flow.prepare_routines(manager, [])
    manager.state.in_game_time = 10

    # Act
    await flow.settle_routines(manager)
    before_notice = manager.scene_of()
    notes = await flow.prepare_routines(manager, [])
    during_narration = manager.scene_of()
    await flow.settle_routines(manager)

    # Assert
    assert before_notice == during_narration == "MARKET"
    assert len(notes) == 1 and "Mara has to leave for Bakery" in notes[0]
    assert manager.scene_of() == "BAKERY"
    assert await flow.prepare_routines(manager, []) == []


@pytest.mark.asyncio
async def test_npc_enters_the_players_scene_with_a_note():
    # Arrange
    manager = _Manager([_npc()], scene="BAKERY")
    await flow.prepare_routines(manager, [])
    manager.state.in_game_time = 10
    await flow.settle_routines(manager)
    unseen = manager.scene_of()

    # Act
    notes = await flow.prepare_routines(manager, [])

    # Assert
    assert unseen == "MARKET"
    assert notes == ["Mara arrives in this scene now (kneading dough)."]
    assert manager.scene_of() == "BAKERY"


@pytest.mark.asyncio
async def test_on_arrival_everybody_is_already_in_place():
    # Arrange: a journey moved the clock while the player changed scenes.
    manager = _Manager([_npc()])
    await flow.prepare_routines(manager, [])
    manager.state.current_scene_id = "MARKET"
    manager.state.in_game_time = 60

    # Act
    notes = await flow.prepare_routines(manager, [])

    # Assert
    assert notes == [] and manager.scene_of() == "BAKERY"


@pytest.mark.asyncio
async def test_stay_while_engaged_holds_until_the_player_turns_away():
    # Arrange
    manager = _Manager([_npc(stay_while_engaged=True)], scene="MARKET")
    await flow.prepare_routines(manager, [])
    manager.state.in_game_time = 10

    # Act
    engaged = await flow.prepare_routines(manager, ["mara"])
    await flow.settle_routines(manager)
    stayed = manager.scene_of()
    ignored = await flow.prepare_routines(manager, [])

    # Assert
    assert engaged == [] and stayed == "MARKET"
    assert len(ignored) == 1


@pytest.mark.asyncio
async def test_story_move_holds_until_the_next_window():
    # Arrange
    manager = _Manager([_npc()])
    manager.state.in_game_time = 10
    await flow.settle_routines(manager)
    manager.state.entity_states["MARA"]["current_scene_id"] = "HOME"

    # Act
    manager.state.in_game_time = 120
    await flow.settle_routines(manager)
    held = manager.scene_of()
    manager.state.in_game_time = 11 * 60
    await flow.settle_routines(manager)

    # Assert: outside all windows she is back at her own start scene.
    assert held == "HOME" and manager.scene_of() == "MARKET"


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["combat", "dialog", "sequence", "clock", "feature", "units"])
async def test_routines_stand_still(case):
    # Arrange
    manager = _Manager([_npc()])
    manager.state.in_game_time = 10
    if case == "combat":
        manager.combat = True
    elif case == "dialog":
        manager.state.entity_states["__pending_dialog__"] = {"prompt": "?", "options": ["a"]}
    elif case == "sequence":
        manager.adventure.sequences = [{"id": "SIEGE", "order": 1, "routines_paused": True}]
        manager.state.active_sequence_id = "SIEGE"
    elif case == "clock":
        manager.adventure.clock_enabled = False
    elif case == "feature":
        manager.adventure.features = {"npc_routines": "off"}
    else:
        manager.state.time_system = "custom_units"

    # Act
    await flow.settle_routines(manager)

    # Assert
    assert manager.scene_of() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", [{"is_hidden": True}, {"is_defeated": True}, "companion"])
async def test_hidden_defeated_and_companion_npcs_do_not_move(entry):
    # Arrange
    manager = _Manager([_npc()])
    manager.state.in_game_time = 10
    if entry == "companion":
        manager.state.entity_states = {"__party__": {"active_id": "MARA", "recruited": ["MARA"]}}
    else:
        manager.state.entity_states = {"MARA": entry}

    # Act
    await flow.settle_routines(manager)

    # Assert
    assert manager.scene_of() is None


@pytest.mark.asyncio
async def test_unknown_scene_leaves_the_npc_in_place():
    # Arrange
    routine = [{"from": "00:00", "to": "00:00", "scene_id": "NOWHERE"}]
    manager = _Manager([_npc(routine=routine)])

    # Act
    await flow.settle_routines(manager)

    # Assert
    assert manager.scene_of() is None


def test_seed_places_npcs_but_keeps_moves_of_the_init_script():
    # Arrange
    manager = _Manager([])
    manager.state.in_game_time = 10
    manager.state.entity_states = {"TOM": {"current_scene_id": "PLAZA"}}

    # Act
    flow.seed_routines(
        manager.state, manager.adventure, [_npc(), _npc("TOM")], ["MARKET", "BAKERY", "HOME"]
    )

    # Assert
    records = read_routines(manager.state.entity_states)["npcs"]
    assert manager.scene_of("MARA") == "BAKERY" and manager.scene_of("TOM") == "PLAZA"
    assert records["TOM"]["home"] == "MARKET" and records["TOM"]["key"] == records["MARA"]["key"]


# --- Prompt --------------------------------------------------------------------------------


def _block(npcs, present, message="", states=None):
    labels = {"BAKERY": "Bakery", "HOME": "Mara's home"}
    return routines_prompt_block(npcs, present, states or {}, _at("09:00"), 0, labels, message)


def test_block_lists_present_named_and_related_characters_only():
    # Arrange
    mara, tom, eve = _npc(scene="BAKERY"), _npc("TOM"), _npc("EVE")
    friend = _npc("ANN", scene="PLAZA", relations=[{"npc_id": "TOM", "kind": "FRIEND"}])

    # Act
    present = _block([mara, tom, eve], [mara])
    asked = _block([mara, tom, eve], [], "Where is Eve?")
    related = _block([tom, eve], [friend])

    # Assert
    assert "Mara: kneading dough (until 18:00)" in present and "Tom" not in present
    assert "Eve is not here; usually at this hour: Bakery" in asked and "Tom" not in asked
    assert "Tom is not here" in related and "Eve" not in related
    assert _block([tom], [], "I look around.") == ""


# --- Script API ----------------------------------------------------------------------------


def _script(code: str, states=None, metadata=None):
    context = GameContext(
        avatar_data={"name": "Kael", "hp": 10, "max_hp": 10},
        current_scene_id="PLAZA",
        entities={
            "MARA": {
                "id": "MARA",
                "name": "Mara",
                "entity_type": "NPC",
                "current_scene_id": "MARKET",
                "metadata_json": {"routine": ROUTINE} if metadata is None else metadata,
            }
        },
        in_game_time=60,
        routines=(states or {}).get(ROUTINES_STATE_KEY),
    )
    ScriptRunner().execute_code(code, {"tw": context}, script_id="test")
    return context


@pytest.mark.parametrize(
    ("until", "expected"),
    [(None, None), (500, 500), ("18:00", 600), ("09:00", 1500), ("2h 30m", 210), ("soon", None)],
)
def test_until_tick(until, expected):
    # Act / Assert: elapsed 60, the clock shows 09:00
    assert until_tick(until, 60, 9 * 60) == expected


@pytest.mark.asyncio
async def test_override_sends_the_npc_away_and_ends_at_its_time():
    # Arrange
    manager = _Manager([_npc()])
    manager.state.in_game_time = 60
    await flow.settle_routines(manager)
    script = _script("tw.npcs.get('MARA').routine.override('PLAZA', '10:00', 'waiting for you')")
    apply_routine_ops(manager.state.entity_states, script.changeset.routine_ops)
    manager.state.current_scene_id = "HOME"

    # Act
    await flow.settle_routines(manager)
    away = manager.scene_of()
    manager.state.in_game_time = 130
    await flow.settle_routines(manager)

    # Assert
    assert script.changeset.has_changes and away == "PLAZA"
    assert manager.scene_of() == "BAKERY"


@pytest.mark.asyncio
async def test_open_override_lasts_until_the_next_window_and_pause_until_resume():
    # Arrange
    manager = _Manager([_npc()])
    states = manager.state.entity_states
    apply_routine_ops(states, [{"op": "override", "npc_id": "MARA", "scene_id": "HOME"}])
    manager.state.in_game_time = 60

    # Act
    await flow.settle_routines(manager)
    overridden = manager.scene_of()
    manager.state.in_game_time = 11 * 60
    await flow.settle_routines(manager)
    back = manager.scene_of()
    apply_routine_ops(manager.state.entity_states, [{"op": "pause", "npc_id": "MARA"}])
    manager.state.in_game_time = 15 * 60
    await flow.settle_routines(manager)
    paused = manager.scene_of()
    apply_routine_ops(manager.state.entity_states, [{"op": "resume", "npc_id": "MARA"}])
    await flow.settle_routines(manager)

    # Assert
    assert (overridden, back, paused, manager.scene_of()) == ("HOME", "MARKET", "MARKET", "HOME")


def test_script_reads_routine_and_ignores_npcs_without_one():
    # Act
    code = "r = tw.npcs.get('MARA').routine\ntw.vars.set('at', r.scene_id + '/' + r.activity)"
    reading = _script(code)
    without = _script("tw.npcs.get('MARA').routine.pause()", metadata={})

    # Assert: elapsed 60 from the default start 08:00
    assert reading.changeset.var_updates["at"] == "BAKERY/kneading dough"
    assert without.changeset.routine_ops == []


# --- Authoring -----------------------------------------------------------------------------


def test_routine_survives_blueprint_schema_and_manifest():
    # Arrange
    text = (
        "[Scene: BAKERY] Bakery\nWarm.\n[NPC: MARA] Mara\nin: BAKERY\n"
        "routine: 08:00-18:00 = BAKERY | kneading dough | days: mon-fri | at: the oven\n"
        "routine: 22:00-07:00 = HOME\nstay_while_engaged: yes\n"
        "[Sequence: SIEGE] Siege\nend: The siege is over.\nroutines_paused: yes\n"
    )

    # Act
    blueprint, issues = analyze_blueprint(text)
    npc = next(b for b in blueprint.blocks if b.kind == "npc")
    sequence = next(b for b in blueprint.blocks if b.kind == "sequence")
    routine = npc.fields["routine"].value
    metadata = npc_metadata({"id": "MARA", "routine": routine, "stay_while_engaged": True})
    round_trip = npc_metadata({"id": "MARA", "metadata_json": metadata})

    # Assert
    assert blueprint.issues == []
    assert routine[0]["days"] == ["MON", "TUE", "WED", "THU", "FRI"]
    assert routine[0]["position"] == "the oven" and len(routine) == 2
    assert {"routine", "stay_while_engaged"} <= set(WorldNPCSchema.model_fields)
    assert "routines_paused" in SequenceSchema.model_fields
    assert sequence.fields["routines_paused"].value is True
    assert metadata["routine"] == round_trip["routine"] == routine
    assert round_trip["stay_while_engaged"] is True
    assert "routine" not in npc_metadata({"id": "RAT"})


def test_blueprint_reports_bad_windows():
    # Act
    blueprint, _ = analyze_blueprint(
        "[Scene: INN] Inn\nCozy.\n[NPC: MARA] Mara\nin: INN\nroutine: morning = INN\n"
    )

    # Assert
    assert any("08:00-18:00" in issue.message for issue in blueprint.issues)


def test_editor_can_store_and_clear_a_routine():
    # Arrange
    metadata = {"goal": "x"}
    payload = EntityUpdateRequest(
        target_type="npc", target_id="MARA", routine=[WORK], stay_while_engaged=True
    )

    # Act
    store_routine_fields(metadata, payload.model_dump(include={"routine", "stay_while_engaged"}))
    stored = dict(metadata)
    store_routine_fields(metadata, {"routine": [], "stay_while_engaged": False})

    # Assert
    assert stored == {"goal": "x", "routine": [WORK], "stay_while_engaged": True}
    assert metadata == {"goal": "x"}


def test_generated_world_with_routines_gets_the_clock():
    # Arrange
    with_routine = {"npcs": [{"id": "MARA", "routine": [WORK]}]}
    without = {"npcs": [{"id": "RAT", "routine": None}]}

    # Act
    switch_clock_on_for_routines(with_routine)
    switch_clock_on_for_routines(without)

    # Assert
    assert with_routine["clock_enabled"] is True and "clock_enabled" not in without


def test_feature_module_follows_content_and_needs_the_clock():
    # Act / Assert
    assert content_flags({}, [], [{"id": "MARA", "routine": [WORK]}])["npc_routines"] is True
    assert content_flags({}, [], [{"id": "MARA"}])["npc_routines"] is False
    assert are_routines_enabled(SimpleNamespace(clock_enabled=True, features=None))
    assert not are_routines_enabled(SimpleNamespace(clock_enabled=True, features={"clock": "off"}))


# --- Validator -----------------------------------------------------------------------------


def _findings(check, adventure, routine):
    payload = {
        "adventure": adventure,
        "scenes": [{"id": "BAKERY"}, {"id": "HOME"}],
        "npcs": [{"id": "MARA", "entity_type": "NPC", "metadata_json": {"routine": routine}}],
    }
    return [f.code for f in check(ValidationContext.from_payload(payload))]


def test_validator_checks_scene_clock_and_weekdays():
    # Arrange
    weekday_work = [{**WORK, "days": ["MON"]}]
    dated = {"time_config": {"start_date": "2026-12-25"}}

    # Act / Assert
    bad_scene = [{**WORK, "scene_id": "ATTIC"}]
    assert _findings(check_routine_scenes, {}, ROUTINE) == []
    assert _findings(check_routine_scenes, {}, bad_scene) == ["routine_unknown_scene"]
    assert _findings(check_routine_clock, {"clock_enabled": True}, ROUTINE) == []
    assert _findings(check_routine_clock, {}, []) == []
    assert _findings(check_routine_clock, {}, ROUTINE) == ["routine_without_clock"]
    units = {"clock_enabled": True, "time_system": "units"}
    assert _findings(check_routine_clock, units, ROUTINE) == ["routine_without_clock"]
    assert _findings(check_routine_days, {}, weekday_work) == ["routine_days_without_date"]
    assert _findings(check_routine_days, dated, weekday_work) == []
