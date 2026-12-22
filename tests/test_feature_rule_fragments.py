"""Composed rule texts and read-through helpers for existing switches (#187)."""

from __future__ import annotations

from types import SimpleNamespace

from backend.core import prompts
from backend.engine.features.content import content_flags
from backend.engine.features.rules import (
    compose_mechanics_suffix,
    compose_narration_formatting,
    disabled_feature_ids,
    is_audio_enabled,
    is_chatter_enabled,
    is_clock_enabled,
    is_fast_travel_enabled,
    rule_mode,
)


def test_composed_rule_texts_are_byte_identical_when_nothing_is_disabled() -> None:
    assert compose_mechanics_suffix("strict") == prompts.GM_MECHANICS_SUFFIX
    assert compose_mechanics_suffix(None) == prompts.GM_MECHANICS_SUFFIX
    assert compose_mechanics_suffix("story") == prompts.GM_STORY_MECHANICS_SUFFIX
    assert compose_narration_formatting() == prompts.GM_NARRATION_MANDATORY_FORMATTING


def test_pass1_suffix_omits_disabled_clock_and_npc_memory_fragments() -> None:
    text = compose_mechanics_suffix("strict", disabled=frozenset({"clock", "npc_memory"}))

    assert prompts.GM_MECHANICS_TIME_RULE not in text
    assert prompts.GM_MECHANICS_NPC_MEMORY_SENTENCE not in text
    assert "QUESTS:" in text
    assert "AWARDS:" in text


def test_pass2_formatting_omits_npc_banter_when_conversations_are_off() -> None:
    text = compose_narration_formatting(disabled=frozenset({"npc_conversations"}))

    assert prompts.GM_NARRATION_NPC_BANTER_SENTENCE not in text
    assert "NPC INITIATIVE RULE:" in text


def test_existing_switch_helpers_read_legacy_fields() -> None:
    adv = SimpleNamespace(
        clock_enabled=False,
        fast_travel_enabled=False,
        audio_enabled=False,
        npc_conversations={"chatter": "NORMAL"},
        rule_enforcement_mode="STORY",
    )

    assert is_clock_enabled(adv) is False
    assert is_fast_travel_enabled(adv) is False
    assert is_audio_enabled(adv) is False
    assert is_chatter_enabled(adv) is True
    assert rule_mode(adv) == "story"


def test_disabled_feature_ids_combine_auto_and_legacy_switches() -> None:
    adv = SimpleNamespace(
        features=None,
        clock_enabled=False,
        fast_travel_enabled=False,
        audio_enabled=True,
    )
    flags = content_flags(
        {"clock_enabled": False, "audio_tracks": [{"id": "theme"}]},
        [{"id": "A", "is_fast_travel_point": True}],
        [],
    )

    disabled = disabled_feature_ids(adv, flags)

    assert "clock" in disabled
    assert "fast_travel" in disabled
    assert "npc_memory" in disabled
    assert "audio" not in disabled
