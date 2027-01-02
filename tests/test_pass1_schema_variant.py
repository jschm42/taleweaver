"""Pass 1 schema without the fields of switched-off feature modules (issue #186)."""

from __future__ import annotations

from types import SimpleNamespace

from backend.engine.features.settings import disabled_pass1_fields
from backend.engine.interaction.llm_intents import MechanicsIntent, mechanics_intent_for
from backend.engine.turn.turn_llm_pipeline import _feature_content_flags


def test_no_disabled_fields_keeps_the_full_schema() -> None:
    assert mechanics_intent_for(frozenset()) is MechanicsIntent


def test_disabled_fields_are_left_out_and_the_variant_is_cached() -> None:
    fields = frozenset({"npc_memories"})

    variant = mechanics_intent_for(fields)

    assert "npc_memories" not in variant.model_fields
    assert "npc_memories" in MechanicsIntent.model_fields
    assert "updated_entities" in variant.model_fields
    assert mechanics_intent_for(frozenset({"npc_memories"})) is variant


def test_variant_still_validates_a_plain_intent() -> None:
    variant = mechanics_intent_for(frozenset({"npc_memories"}))

    intent = variant.model_validate(
        {"narrative_description": "The door creaks.", "npc_memories": [{}]}
    )

    assert intent.narrative_description == "The door creaks."


def test_npc_memory_fields_are_disabled_unless_the_module_applies() -> None:
    memory_npc = {"metadata_json": {"memory_slots": 2}}

    has = dict.fromkeys(("npc_memory", "npc_attitude", "checks", "item_stacks"), True)
    lacks = {**has, "npc_memory": False}

    assert disabled_pass1_fields({"npc_memory": "off"}, has) == {"npc_memories"}
    assert disabled_pass1_fields(None, has) == frozenset()
    assert disabled_pass1_fields(None, lacks) == {"npc_memories"}
    assert disabled_pass1_fields({"npc_memory": "on"}, lacks) == frozenset()
    assert memory_npc  # content detection itself is covered in test_feature_modules.py


def test_turn_content_flags_come_from_the_adventure_and_the_world() -> None:
    adventure = SimpleNamespace(
        cutscenes=None, audio_tracks=[{"id": "theme"}], npc_conversations=None
    )
    world = SimpleNamespace(
        all_scenes=[SimpleNamespace(is_fast_travel_point=True, image_variants=None, spawners=None)],
        all_entities=[
            SimpleNamespace(entity_type="NPC", metadata_json={"memory_slots": 1}),
            SimpleNamespace(
                entity_type="OBJECT", item_type="WEAPON", metadata_json={"resource": {"max": 3}}
            ),
        ],
        all_exits=[SimpleNamespace(access={"open_hours": [["08:00", "18:00"]]})],
    )

    flags = _feature_content_flags(adventure, world)

    assert flags["audio"] and flags["fast_travel"] and flags["npc_memory"]
    assert flags["exit_access"] is True
    assert flags["item_resources"] is True
    assert flags["item_action_guards"] is False
    assert flags["cutscenes"] is False
