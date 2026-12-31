"""Dice checks: levels, chances and grades, the retry rule and what a failure takes away."""

from types import SimpleNamespace

import pytest

from backend.engine.checks.core import CheckBonus, CheckOutcome, normalize_bonuses, odds_for
from backend.engine.checks.gating import apply_outcome
from backend.engine.checks.messages import check_message
from backend.engine.checks.state import (
    CHECKS_KEY,
    force_next_die,
    has_failed,
    remember_failure,
    roll_die,
    situation,
)
from backend.engine.rules.rule_engine import (
    EntityMovement,
    ExitUpdate,
    GameEvent,
    InventoryItem,
    SkillCheckRequest,
    WorldEntityUpdate,
)


def _outcome(die: int, attribute: int = 10, level: str = "medium", stat: str = "dexterity"):
    return CheckOutcome(odds_for({stat: attribute}, stat, level), die, "climb the wall")


@pytest.mark.parametrize(
    ("level", "attribute", "chance"),
    [
        ("easy", 8, 65),
        ("easy", 14, 95),
        ("medium", 10, 55),
        ("medium", 14, 75),
        ("hard", 16, 65),
        ("very_hard", 8, 5),
        ("very_hard", 1, 5),
        ("easy", 30, 95),
    ],
)
def test_chance_of_a_full_success(level, attribute, chance):
    assert odds_for({"charisma": attribute}, "charisma", level).chance == chance


def test_the_narrow_chance_comes_on_top():
    odds = odds_for({"charisma": 14}, "charisma", "medium")
    assert (odds.chance, odds.narrow_chance) == (75, 15)


@pytest.mark.parametrize(
    ("die", "grade", "success"),
    [
        (20, "critical", True),
        (10, "success", True),
        (9, "narrow", True),
        (7, "narrow", True),
        (6, "failure", False),
        (1, "fumble", False),
    ],
)
def test_grades(die, grade, success):
    outcome = _outcome(die)
    assert (outcome.grade, outcome.success) == (grade, success)


def test_a_one_fails_and_a_twenty_succeeds_whatever_the_numbers_say():
    assert _outcome(1, attribute=40, level="easy").grade == "fumble"
    assert _outcome(20, attribute=1, level="very_hard").grade == "critical"


def test_bonuses_are_steps_of_two_capped_at_six():
    bonuses = normalize_bonuses([{"label": f"b{i}", "value": 50} for i in range(5)])
    assert {b.value for b in bonuses} == {2}
    assert odds_for({}, "wisdom", "easy", bonuses).bonus == 6
    assert odds_for({}, "wisdom", "easy", [CheckBonus("x", -2)] * 5).bonus == -6
    assert normalize_bonuses("nonsense") == ()


def test_near_misses_of_the_model_are_understood():
    request = SkillCheckRequest(stat="DEX", difficulty="Very Hard", reason="x")
    assert (request.stat, request.difficulty) == ("dexterity", "very_hard")
    assert SkillCheckRequest(stat="luck", difficulty="17").difficulty == "medium"


def test_message_shows_chance_bonus_and_grade():
    odds = odds_for({"charisma": 14}, "charisma", "hard", [CheckBonus("Forged papers", 2)])
    text = check_message(CheckOutcome(odds, 5, "Fool the guard"))
    assert text == (
        "**CHARISMA CHECK** (hard · 65%): Fool the guard\n"
        "Roll: 5 + 14 + 2 (Forged papers +2) = **21** (vs 24) -> **NARROW SUCCESS**"
    )


def _state(**extra):
    return SimpleNamespace(entity_states={}, active_sequence_id="CH1", **extra)


def test_a_forced_die_is_used_once(monkeypatch):
    monkeypatch.setattr("random.randint", lambda _a, _b: 3)
    state = _state()
    force_next_die(state, 15)
    assert (roll_die(state), roll_die(state)) == (15, 3)
    assert CHECKS_KEY not in state.entity_states


def test_a_failed_attempt_can_be_repeated_only_after_something_changed():
    state, avatar = _state(), SimpleNamespace(inventory=[{"id": "ROPE"}])
    before = situation(state, avatar, {"dexterity": 12})
    remember_failure(state, "YARD", "dexterity", ["wall"], before)

    assert has_failed(state, "YARD", "dexterity", ["WALL", "ROOF"], before)
    assert not has_failed(state, "YARD", "strength", ["WALL"], before)
    assert not has_failed(state, "YARD", "dexterity", ["GATE"], before)
    assert not has_failed(state, "YARD", "dexterity", [], before)

    avatar.inventory.append({"id": "HOOK"})
    assert not has_failed(
        state, "YARD", "dexterity", ["WALL"], situation(state, avatar, {"dexterity": 12})
    )


def _event() -> GameEvent:
    return GameEvent(
        narrative_description="You slip through and grab the gem.",
        new_scene_id="VAULT",
        exit_label="window",
        hp_change=-3,
        stamina_change=5,
        updated_exits=[
            ExitUpdate(from_scene_id="YARD", to_scene_id="VAULT", is_locked=False),
            ExitUpdate(from_scene_id="YARD", to_scene_id="STREET", is_locked=True),
        ],
        updated_entities=[
            WorldEntityUpdate(entity_id="CHEST", locked=False),
            WorldEntityUpdate(entity_id="GUARD", notes="suspicious", is_defeated=True),
        ],
        moved_entities=[EntityMovement(entity_id="GEM", to_scene_id="INVENTORY")],
        new_inventory_items=[InventoryItem(id="COIN", name="Coin")],
        completed_quest_ids=["Q1"],
        earned_award_keys=["thief"],
        sequence_completed=True,
        extra_time_minutes=10,
    )


def test_a_failure_drops_every_gain_and_keeps_the_costs():
    event = _event()
    apply_outcome(event, _outcome(3), None)

    assert event.new_scene_id is None and event.exit_label is None
    assert [e.to_scene_id for e in event.updated_exits] == ["STREET"]
    assert [(e.entity_id, e.notes, e.is_defeated) for e in event.updated_entities] == [
        ("GUARD", "suspicious", None)
    ]
    assert not event.moved_entities and not event.new_inventory_items
    assert not event.completed_quest_ids and not event.earned_award_keys
    assert event.sequence_completed is False
    assert (event.hp_change, event.stamina_change, event.extra_time_minutes) == (-3, 0, 10)
    assert event.narrative_description == "The attempt fails: climb the wall."


def test_a_failure_drops_only_what_depends_on_the_check():
    event = _event()
    apply_outcome(event, _outcome(3), ["CHEST"])

    assert event.new_scene_id == "VAULT"
    assert [e.entity_id for e in event.updated_entities] == ["GUARD"]
    assert event.moved_entities and event.new_inventory_items
    # Progress never comes from a message whose check failed.
    assert not event.completed_quest_ids


def test_unknown_dependencies_count_as_everything():
    event = _event()
    apply_outcome(event, _outcome(3), ["NO_SUCH_THING"])
    assert event.new_scene_id is None and not event.new_inventory_items


def test_a_success_keeps_everything_and_a_narrow_one_costs_stamina():
    event = _event()
    apply_outcome(event, _outcome(15), None)
    assert (event.new_scene_id, event.stamina_change) == ("VAULT", 5)

    apply_outcome(event, _outcome(8), None)
    assert (event.new_scene_id, event.stamina_change) == ("VAULT", -10)
