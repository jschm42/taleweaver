"""The feature modules and the content that makes ``auto`` switch them on.

A module is only detected from plain data (the adventure dict, scene dicts, NPC dicts), so the
validator and the runtime can share it without importing each other.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.engine.conversations.settings import (
    NPC_CONVERSATIONS_FIELD,
    normalize_conversation_settings,
)
from backend.engine.cutscenes.library import normalize_cutscenes
from backend.engine.rules.action_guards import has_action_guards
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.item_resources import has_item_resource
from backend.engine.rules.item_stacks import has_item_stack
from backend.engine.rules.npc_memory import MEMORY_SLOTS_KEY, memory_slots
from backend.engine.rules.npc_routines import ROUTINE_KEY, normalize_routine
from backend.engine.rules.scene_image_variants import normalize_variants
from backend.engine.rules.spawners import SPAWNERS_KEY, normalize_spawners

Data = Mapping[str, Any]
RELATIONS_KEY = "relations"
TOPICS_KEY = "conversation_topics"


@dataclass(frozen=True)
class FeatureContent:
    """The adventure data a feature module looks at, as plain dicts."""

    adventure: Data
    scenes: Iterable[Data]
    npcs: Iterable[Data]
    exits: Iterable[Data] = ()
    objects: Iterable[Data] = ()


@dataclass(frozen=True)
class FeatureModule:
    """One switchable feature: its id, the author-facing label and its content check."""

    id: str
    label: str
    description: str
    has_content: Callable[[FeatureContent], bool]
    # Pass 1 (MechanicsIntent) fields the module adds; left out of the schema while it is off.
    pass1_fields: frozenset[str] = frozenset()


def _npc_field(npc: Data, key: str) -> Any:
    """A top-level NPC field or the one in ``metadata_json`` (where the engine stores it)."""
    if key in npc:
        return npc.get(key)
    metadata = npc.get("metadata_json")
    return metadata.get(key) if isinstance(metadata, Mapping) else None


def _has_npc_memory(content: FeatureContent) -> bool:
    slots = (
        memory_slots({MEMORY_SLOTS_KEY: _npc_field(npc, MEMORY_SLOTS_KEY)}) for npc in content.npcs
    )
    return any(count > 0 for count in slots)


def _has_npc_attitude(content: FeatureContent) -> bool:
    if content.adventure.get("rule_enforcement_mode") in ("story", "chat"):
        return False
    return any(_npc_field(npc, "attitude") is not None for npc in content.npcs)


def _has_npc_conversations(content: FeatureContent) -> bool:
    if normalize_conversation_settings(content.adventure.get(NPC_CONVERSATIONS_FIELD)):
        return True
    return any(
        _npc_field(npc, RELATIONS_KEY) or _npc_field(npc, TOPICS_KEY) for npc in content.npcs
    )


def _has_npc_routines(content: FeatureContent) -> bool:
    return any(normalize_routine(_npc_field(npc, ROUTINE_KEY)) for npc in content.npcs)


def _has_spawners(content: FeatureContent) -> bool:
    return any(normalize_spawners(scene.get(SPAWNERS_KEY)) for scene in content.scenes)


def _has_exit_access(content: FeatureContent) -> bool:
    return any(normalize_access(entry.get("access")) for entry in content.exits)


def _has_scene_variants(content: FeatureContent) -> bool:
    return any(normalize_variants(scene.get("image_variants")) for scene in content.scenes)


def _has_cutscenes(content: FeatureContent) -> bool:
    return bool(normalize_cutscenes(content.adventure.get("cutscenes")))


def _has_fast_travel(content: FeatureContent) -> bool:
    return any(scene.get("is_fast_travel_point") is True for scene in content.scenes)


def _has_audio(content: FeatureContent) -> bool:
    tracks = content.adventure.get("audio_tracks")
    return isinstance(tracks, list) and any(isinstance(t, Mapping) for t in tracks)


def _has_clock(content: FeatureContent) -> bool:
    return content.adventure.get("clock_enabled") is True


def _rolls_checks(content: FeatureContent) -> bool:
    return content.adventure.get("rule_enforcement_mode") != "chat"


def _has_action_guards(content: FeatureContent) -> bool:
    return any(has_action_guards(obj) for obj in content.objects)


def _has_item_resources(content: FeatureContent) -> bool:
    return any(has_item_resource(obj) for obj in content.objects)


def _has_item_stacks(content: FeatureContent) -> bool:
    return any(has_item_stack(obj) for obj in content.objects)


FEATURE_MODULES: tuple[FeatureModule, ...] = (
    FeatureModule(
        "checks",
        "Dice checks",
        "The Game Master asks for a roll when the player tries something risky. Checks the "
        "author wrote always roll.",
        _rolls_checks,
        pass1_fields=frozenset({"requested_skill_checks"}),
    ),
    FeatureModule(
        "npc_memory",
        "NPC memory",
        "NPCs remember short facts about the protagonist.",
        _has_npc_memory,
        pass1_fields=frozenset({"npc_memories"}),
    ),
    FeatureModule(
        "npc_attitude",
        "NPC attitude",
        "NPCs like or dislike the hero, react to first meetings, insults and favours, and are "
        "easier or harder to persuade. Rule mode RPG only.",
        _has_npc_attitude,
        pass1_fields=frozenset({"npc_reactions"}),
    ),
    FeatureModule(
        "npc_conversations",
        "NPC conversations",
        "NPCs talk to each other and gossip, with relations and topics.",
        _has_npc_conversations,
    ),
    FeatureModule(
        "npc_routines",
        "NPC daily routines",
        "NPCs change their place and activity with the time of day. Needs the clock.",
        _has_npc_routines,
    ),
    FeatureModule(
        "npc_spawners",
        "Scene spawners",
        "Scenes that fill with copies of an NPC, at certain hours or under a condition.",
        _has_spawners,
    ),
    FeatureModule(
        "exit_access",
        "Opening hours",
        "Exits that are open at certain hours or while an NPC is there. Hours need the clock.",
        _has_exit_access,
    ),
    FeatureModule(
        "scene_variants",
        "Day and night images",
        "Scenes with own images for dawn, dusk and night. The time of day needs the clock.",
        _has_scene_variants,
    ),
    FeatureModule(
        "cutscenes",
        "Cut-scenes",
        "Narrated slide shows at the start, at chapters and when scripts play them.",
        _has_cutscenes,
    ),
    FeatureModule(
        "fast_travel",
        "Fast travel",
        "Scenes marked as fast travel points can be reached in one step.",
        _has_fast_travel,
    ),
    FeatureModule(
        "audio",
        "Audio",
        "Background tracks for scenes and the title track.",
        _has_audio,
    ),
    FeatureModule(
        "clock",
        "Clock & time",
        "Game clock, time-based rules and time overrides.",
        _has_clock,
    ),
    FeatureModule(
        "item_action_guards",
        "Item action guards",
        "Conditions that allow or block equipping, unequipping, using, picking up, dropping or transferring an item.",
        _has_action_guards,
    ),
    FeatureModule(
        "item_resources",
        "Item resources",
        "Items track charges, ammunition, fuel or durability, spend on use, and show their level in the inventory and prompts.",
        _has_item_resources,
    ),
    FeatureModule(
        "item_stacks",
        "Item stacks",
        "The Game Master counts how many coins, arrows or potions the player uses, gives or "
        "takes in free text. Switched off, stacks still work with buttons and scripts.",
        _has_item_stacks,
        pass1_fields=frozenset({"stack_amounts"}),
    ),
)

FEATURE_IDS: frozenset[str] = frozenset(module.id for module in FEATURE_MODULES)


def module_by_id(feature_id: str) -> FeatureModule | None:
    return next((module for module in FEATURE_MODULES if module.id == feature_id), None)
