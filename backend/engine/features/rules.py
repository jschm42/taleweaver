"""Read-through helpers for existing adventure switches and module-composed rule texts (#187).

Existing columns (`clock_enabled`, `fast_travel_enabled`, `audio_enabled`, `npc_conversations`,
`rule_enforcement_mode`) keep their stored values and are read through this module. Rule prompt
texts are composed from the shared constants in ``backend.core.prompts`` so output stays
byte-identical when every feature module is active and drops disabled fragments cleanly.
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import Any

from backend.core import prompts
from backend.engine.conversations.settings import normalize_conversation_settings
from backend.engine.features.settings import OFF, disabled_features, feature_state


def is_clock_enabled(adventure: Any) -> bool:
    return bool(getattr(adventure, "clock_enabled", False))


def is_clock_running(adventure: Any) -> bool:
    """The clock is on and its feature module is not switched off."""
    clock_off = feature_state(getattr(adventure, "features", None), "clock") == OFF
    return is_clock_enabled(adventure) and not clock_off


def is_fast_travel_enabled(adventure: Any) -> bool:
    return getattr(adventure, "fast_travel_enabled", True) is not False


def is_audio_enabled(adventure: Any) -> bool:
    return bool(getattr(adventure, "audio_enabled", True))


def is_chatter_enabled(adventure: Any) -> bool:
    return bool(normalize_conversation_settings(getattr(adventure, "npc_conversations", None)))


def are_routines_enabled(adventure: Any) -> bool:
    """NPC routines run unless switched off; they need the clock (an adventure with content)."""
    features = getattr(adventure, "features", None)
    return is_clock_running(adventure) and feature_state(features, "npc_routines") != OFF


def are_spawners_enabled(adventure: Any) -> bool:
    """Scene spawners work unless the module is switched off; only their hours need the clock."""
    return feature_state(getattr(adventure, "features", None), "npc_spawners") != OFF


def is_exit_access_enabled(adventure: Any) -> bool:
    """Exits can be closed unless the module is switched off (an adventure with content)."""
    return feature_state(getattr(adventure, "features", None), "exit_access") != OFF


def are_opening_hours_enabled(adventure: Any) -> bool:
    """Hours need the running clock; "NPC present" works without it."""
    return is_clock_running(adventure)


def are_scene_variants_enabled(adventure: Any) -> bool:
    """Scenes show their dawn/dusk/night images unless the module is switched off."""
    return feature_state(getattr(adventure, "features", None), "scene_variants") != OFF


def are_action_guards_enabled(adventure: Any) -> bool:
    """Item action guards run unless the module is switched off."""
    return feature_state(getattr(adventure, "features", None), "item_action_guards") != OFF


def are_item_resources_enabled(adventure: Any) -> bool:
    """Item resources apply unless the module is switched off."""
    return feature_state(getattr(adventure, "features", None), "item_resources") != OFF


def rule_mode(adventure: Any) -> str:
    """Normalized rule mode: ``rpg``, ``story`` or ``chat``."""
    raw = str(getattr(adventure, "rule_enforcement_mode", "") or "").strip().lower()
    if raw in ("story", "chat"):
        return raw
    return "rpg"


def disabled_feature_ids(adventure: Any, content_flags: dict[str, bool]) -> frozenset[str]:
    """Modules switched off by ``features`` or by existing legacy boolean switches."""
    disabled = set(disabled_features(getattr(adventure, "features", None), content_flags))
    if not is_clock_enabled(adventure) and "clock" not in (
        getattr(adventure, "features", None) or {}
    ):
        disabled.add("clock")
    if not is_fast_travel_enabled(adventure):
        disabled.add("fast_travel")
    if not is_audio_enabled(adventure):
        disabled.add("audio")
    return frozenset(disabled)


_PASS1_FRAGMENTS: tuple[tuple[str, str], ...] = (
    ("checks", prompts.GM_MECHANICS_CHECK_RULE),
    ("clock", prompts.GM_MECHANICS_TIME_RULE),
    ("item_stacks", prompts.GM_MECHANICS_ITEM_STACK_RULE),
    ("npc_memory", prompts.GM_MECHANICS_NPC_MEMORY_SENTENCE),
)

_PASS2_FRAGMENTS: tuple[tuple[str, str], ...] = (
    ("npc_conversations", prompts.GM_NARRATION_NPC_BANTER_SENTENCE),
)


def compose_mechanics_suffix(
    rule_enforcement_mode: str | None,
    *,
    disabled: AbstractSet[str] = frozenset(),
) -> str:
    """The Pass 1 rules suffix with fragments of disabled feature modules omitted."""
    text = (
        prompts.GM_STORY_MECHANICS_SUFFIX
        if rule_enforcement_mode == "story"
        else prompts.GM_MECHANICS_SUFFIX
    )
    if not disabled:
        return text
    for feature_id, fragment in _PASS1_FRAGMENTS:
        if feature_id in disabled:
            text = text.replace(fragment, "")
    return text


def compose_narration_formatting(
    *,
    disabled: AbstractSet[str] = frozenset(),
) -> str:
    """The Pass 2 mandatory formatting block with fragments of disabled modules omitted."""
    text = prompts.GM_NARRATION_MANDATORY_FORMATTING
    if not disabled:
        return text
    for feature_id, fragment in _PASS2_FRAGMENTS:
        if feature_id in disabled:
            text = text.replace(fragment, "")
    return text
