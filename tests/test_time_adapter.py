"""Tests for Phase 1: neutral tick time model, TimeFormatAdapter, tw.time, and GM boundary."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.engine.rules.game_clock import (
    apply_gm_time_request,
    clock_view,
    collect_due_events,
    default_max_ticks_per_turn,
    default_ticks_per_turn,
    narration_tick,
    read_clock,
)
from backend.engine.rules.rule_engine import AdventureGeneratorToolIntent, GameEvent
from backend.engine.rules.travel_time import travel_note, travel_ticks_of
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.scripting.time_proxy import TimeProxy
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.time import (
    TimeFormatAdapter,
    format_duration_ticks,
    format_ticks,
    gm_time_scale_note,
    parse_to_ticks,
    to_units,
    units_to_ticks,
)
from backend.engine.turn.turn_helpers import TurnProgressionBuilder
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState

HOURGLASS_CFG = {
    "ticks_per_unit": 60,
    "unit_name": "Hourglass",
    "unit_name_plural": "Hourglasses",
    "sub_unit_name": "Grain",
    "sub_unit_plural": "Grains",
    "display_mode": "mixed",
    "ticks_per_turn": 5,
    "max_ticks_per_turn": 120,
    "initial_ticks": 0,
}

DEFINITIONS = Path(__file__).resolve().parents[1] / "frontend/src/utils/twScriptApiDefinitions.ts"


# --- TimeFormatAdapter formatting & parsing ------------------------------------------------


@pytest.mark.parametrize(
    ("ticks", "mode", "expected"),
    [
        (0, "mixed", "0 Hourglasses"),
        (1, "mixed", "1 Grain"),
        (15, "mixed", "15 Grains"),
        (60, "mixed", "1 Hourglass"),
        (61, "mixed", "1 Hourglass, 1 Grain"),
        (90, "mixed", "1 Hourglass, 30 Grains"),
        (135, "mixed", "2 Hourglasses, 15 Grains"),
        (0, "decimal", "0 Hourglasses"),
        (60, "decimal", "1 Hourglass"),
        (90, "decimal", "1.5 Hourglasses"),
        (135, "decimal", "2.25 Hourglasses"),
    ],
)
def test_custom_units_formatting_modes(ticks: int, mode: str, expected: str) -> None:
    # Arrange
    cfg = {**HOURGLASS_CFG, "display_mode": mode}

    # Act
    result = format_ticks(ticks, time_system="custom_units", time_config=cfg)

    # Assert
    assert result == expected


def test_custom_units_initial_ticks_vs_duration() -> None:
    # Arrange
    cfg = {**HOURGLASS_CFG, "initial_ticks": 60}

    # Act
    clock_display = format_ticks(30, time_system="custom_units", time_config=cfg)
    duration_display = format_duration_ticks(30, time_system="custom_units", time_config=cfg)

    # Assert
    assert clock_display == "1 Hourglass, 30 Grains"
    assert duration_display == "30 Grains"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("5m", 5),
        ("1h 30m", 90),
        ("5t", 5),
        ("2u", 120),
        ("1.5u", 90),
        ("2u 15t", 135),
        ("1:30", 90),
        (90, 90),
    ],
)
def test_parse_to_ticks_accepts_unit_and_tick_tokens(raw, expected: int) -> None:
    # Act / Assert
    assert parse_to_ticks(raw, time_system="custom_units", time_config=HOURGLASS_CFG) == expected


@pytest.mark.parametrize("raw", ["", "soon", "2 hours", ".5u", "1.u", "1..2u", True, None])
def test_parse_to_ticks_rejects_invalid_inputs(raw) -> None:
    # Act / Assert
    assert parse_to_ticks(raw, time_system="custom_units", time_config=HOURGLASS_CFG) is None


def test_unit_conversions_roundtrip() -> None:
    # Act / Assert
    assert TimeFormatAdapter.to_units(90, "custom_units", HOURGLASS_CFG) == pytest.approx(1.5)
    assert units_to_ticks(1.5, "custom_units", HOURGLASS_CFG) == 90
    assert to_units(42, "units", {"unit_name": "Blobs"}) == pytest.approx(42.0)


# --- SessionState synonym & config fallbacks -----------------------------------------------


def test_session_state_elapsed_ticks_synonym() -> None:
    # Arrange
    state = SessionState(in_game_time=45)

    # Act / Assert
    assert state.elapsed_ticks == 45
    state.elapsed_ticks = 90
    assert state.in_game_time == 90


def test_config_and_travel_fallbacks() -> None:
    # Arrange
    adv_ticks = SimpleNamespace(
        time_per_turn=5,
        max_time_per_turn=30,
        time_config={"ticks_per_turn": 10, "max_ticks_per_turn": 120},
    )
    adv_legacy = SimpleNamespace(time_per_turn=7, max_time_per_turn=25, time_config=None)
    exit_ticks = SimpleNamespace(travel_ticks=90, travel_minutes=None, travel_label="canal")
    exit_legacy = SimpleNamespace(travel_minutes=45, travel_label=None)

    # Act / Assert
    assert default_ticks_per_turn(adv_ticks) == 10
    assert default_max_ticks_per_turn(adv_ticks) == 120
    assert default_ticks_per_turn(adv_legacy) == 7
    assert default_max_ticks_per_turn(adv_legacy) == 25
    assert travel_ticks_of(exit_ticks) == 90
    assert travel_ticks_of(exit_legacy) == 45
    assert (
        travel_note(exit_ticks, 90, time_system="custom_units", time_config=HOURGLASS_CFG)
        == "The journey (canal) takes 1 Hourglass, 30 Grains."
    )


# --- tw.time API & naming collision resolution ---------------------------------------------


def test_tw_time_elapsed_ticks_turn_count_and_adapter_methods() -> None:
    # Arrange
    state = SimpleNamespace(
        in_game_time=30,
        entity_states={},
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    adv = SimpleNamespace(time_per_turn=5, gm_time_control=True, time_config=HOURGLASS_CFG)
    clock = read_clock({})
    _, _ = narration_tick(30, clock, adv)  # turn_count becomes 1
    state.entity_states["__game_clock__"] = clock
    ctx = GameContext(in_game_time=30, clock=clock_view(state, adv))

    code = (
        "tw.time.advance('1u')\n"
        "tw.vars.set('elapsed', tw.time.elapsed_ticks)\n"
        "tw.vars.set('now', tw.time.now)\n"
        "tw.vars.set('turn_count', tw.time.turn_count)\n"
        "tw.vars.set('legacy_ticks', tw.time.ticks)\n"
        "tw.vars.set('fmt_custom', tw.time.format_ticks(135))\n"
        "tw.vars.set('fmt_dur', tw.time.format_duration(90))\n"
        "tw.vars.set('units', tw.time.to_units())\n"
        "tw.vars.set('parsed', tw.time.parse('2u'))\n"
        "def chime(ev):\n"
        "    pass\n"
        "tw.time.every('5t', chime, timer_id='TICKER')\n"
        "tw.time.after('2u', chime, timer_id='BELL')\n"
    )

    # Act
    ScriptRunner([]).execute_code(code, {"tw": ctx})

    # Assert
    assert ctx.changeset.var_updates["elapsed"] == 90
    assert ctx.changeset.var_updates["now"] == 90
    assert ctx.changeset.var_updates["turn_count"] == 1
    assert ctx.changeset.var_updates["legacy_ticks"] == 1
    assert ctx.time.format() == "1 Hourglass, 30 Grains"
    assert ctx.changeset.var_updates["fmt_custom"] == "2 Hourglasses, 15 Grains"
    assert ctx.changeset.var_updates["fmt_dur"] == "1 Hourglass, 30 Grains"
    assert ctx.changeset.var_updates["units"] == pytest.approx(1.5)
    assert ctx.changeset.var_updates["parsed"] == 120
    assert {t["id"]: t["at"] for t in ctx.time.timers} == {"TICKER": 95, "BELL": 210}


def test_on_time_reached_supports_unit_expressions() -> None:
    # Arrange
    scripts = [{"id": "HOUR2", "trigger": "on_time_reached", "target_id": "2u", "code": "pass"}]
    clock = read_clock({})

    # Act
    before = collect_due_events(100, clock, scripts, "custom_units", HOURGLASS_CFG)
    at_due = collect_due_events(120, clock, scripts, "custom_units", HOURGLASS_CFG)

    # Assert
    assert before == []
    assert [e["id"] for e in at_due] == ["HOUR2"]


# --- GM boundary ---------------------------------------------------------------------------


def test_gm_boundary_converts_units_and_formats_prompt() -> None:
    # Arrange
    state = SimpleNamespace(
        in_game_time=0,
        entity_states={},
        start_datetime=None,
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    adv = SimpleNamespace(
        time_per_turn=5,
        max_time_per_turn=120,
        gm_time_control=True,
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    event = GameEvent(extra_time_units=1.5)
    avatar = Avatar(id="av-1", user_id="u-1", name="Chronomancer", hp=100, max_hp=100)

    # Act
    changed = apply_gm_time_request(state, adv, event)
    state_block = MemoryManager.build_state_block(
        avatar,
        in_game_time=state.in_game_time,
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    scale_note = gm_time_scale_note("custom_units", HOURGLASS_CFG)

    # Assert
    assert changed is True
    assert state.in_game_time == 90
    assert "1 Hourglass, 30 Grains" in state_block
    assert "90 ticks" not in state_block
    assert "1 Hourglass = 60 Grains" in scale_note
    assert "extra_time_units" in scale_note


def test_gm_boundary_time_override_units_and_intent_forwarding() -> None:
    # Arrange
    state = SimpleNamespace(
        in_game_time=10,
        entity_states={},
        start_datetime=None,
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    adv = SimpleNamespace(
        time_per_turn=5,
        max_time_per_turn=None,
        gm_time_control=True,
        time_system="custom_units",
        time_config=HOURGLASS_CFG,
    )
    intent = AdventureGeneratorToolIntent(extra_time_units=2.0)

    # Act
    forwarded = TurnProgressionBuilder.build_progression_event(intent)
    changed = apply_gm_time_request(state, adv, GameEvent(time_override_units=3.0))

    # Assert
    assert forwarded.extra_time_units == pytest.approx(2.0)
    assert changed is True
    assert state.in_game_time == 180


# --- Editor autocomplete sync --------------------------------------------------------------


def test_every_autocompleted_time_member_exists_on_time_proxy() -> None:
    # Arrange
    source = DEFINITIONS.read_text(encoding="utf-8")
    block = source[source.index("  time: {") : source.index("  audio: {")]
    methods = re.findall(r"name: '(\w+)', kind: 'method'", block)
    props = re.findall(r"name: '(\w+)', kind: 'property'", block)

    # Act / Assert
    assert methods and props
    assert [m for m in methods if not callable(getattr(TimeProxy, m, None))] == []
    assert [p for p in props if not isinstance(getattr(TimeProxy, p, None), property)] == []
