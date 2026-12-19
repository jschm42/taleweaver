"""Talents and special actions in the prompts: detail per pass (issue #183)."""

from __future__ import annotations

from types import SimpleNamespace

from backend.engine.rules.ability_prompt import (
    ABILITY_FULL,
    ABILITY_NAMES,
    ABILITY_SHORT,
    SHORT_DESCRIPTION_CHARS,
    compact_abilities,
    mechanics_detail,
    named_in_message,
)
from backend.engine.sessions.memory_manager import MemoryManager

LONG_TEXT = "Strikes twice in a row against the nearest foe. " * 5
SPECIAL = {
    "id": "double_strike",
    "name": "Double Strike",
    "description": "Two quick blows.",
    "cost": 2,
    "cost_type": "stamina",
    "max_uses": None,
    "is_locked": False,
    "notes": "",
    "tags": [],
}
TALENT = {"id": "keen_eye", "name": "Keen Eye", "description": LONG_TEXT, "unlocked": None}


def _avatar(stats: dict) -> SimpleNamespace:
    return SimpleNamespace(
        name="Mira",
        role="Scout",
        description="",
        hp=10,
        stamina=5,
        mana=0,
        strength=10,
        dexterity=10,
        intelligence=10,
        wisdom=10,
        charisma=10,
        armor_class=12,
        stats=stats,
        equipment={},
        inventory=[],
        status_effects=[],
    )


def test_full_detail_leaves_out_empty_fields() -> None:
    entry = compact_abilities([SPECIAL], ABILITY_FULL)[0]

    assert "notes" not in entry and "tags" not in entry and "max_uses" not in entry
    assert entry["cost"] == 2 and entry["name"] == "Double Strike"


def test_short_detail_keeps_name_and_clipped_description_only() -> None:
    entry = compact_abilities([TALENT], ABILITY_SHORT)[0]

    assert set(entry) == {"name", "description"}
    assert len(entry["description"]) <= SHORT_DESCRIPTION_CHARS


def test_names_detail_is_a_plain_list_of_names() -> None:
    assert compact_abilities([SPECIAL, TALENT], ABILITY_NAMES) == ["Double Strike", "Keen Eye"]


def test_malformed_items_are_skipped() -> None:
    assert compact_abilities([None, "x", {"description": "no name"}], ABILITY_FULL) == []


def test_pass_one_gets_details_in_combat_or_when_an_ability_is_named() -> None:
    stats = {"special_actions": [SPECIAL]}

    assert mechanics_detail(stats, "I look around.", in_combat=True) == ABILITY_FULL
    assert mechanics_detail(stats, "I use Double Strike on the goblin.", False) == ABILITY_FULL
    assert mechanics_detail(stats, "I look around.", False) == ABILITY_NAMES


def test_short_ability_names_do_not_trigger_the_detail() -> None:
    stats = {"talents": [{"name": "Ax"}]}

    assert named_in_message("swing the ax", [{"name": "Ax"}]) is False
    assert mechanics_detail(stats, "swing the ax", False) == ABILITY_NAMES


def test_sheet_in_narration_is_short_and_mechanics_is_names_by_default() -> None:
    avatar = _avatar({"special_actions": [SPECIAL], "talents": [TALENT]})

    narration = MemoryManager.build_state_block(
        avatar, location_detail_level="full", ability_detail=ABILITY_SHORT
    )
    mechanics = MemoryManager.build_state_block(
        avatar, location_detail_level="concise", ability_detail=ABILITY_NAMES
    )

    assert '"cost"' not in narration and '"Double Strike"' in narration
    assert '"Keen Eye"' in mechanics and '"description"' not in mechanics


def test_default_sheet_keeps_full_details_for_other_callers() -> None:
    sheet = MemoryManager.build_character_sheet(_avatar({"special_actions": [SPECIAL]}))

    assert sheet["stats"]["special_actions"][0]["cost"] == 2
