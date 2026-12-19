"""Usual scenes of movable NPCs: a soft hint next to the hard ``allowed_scenes`` limit."""

from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_npc_fields
from backend.api.routes.adventures.entity_transfer_service import (
    _drop_missing_references,
    _TemplateIds,
)
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.topology import check_npc_usual_scenes
from backend.engine.blueprint import analyze_blueprint
from backend.engine.interaction.location_context import _movement_label
from backend.engine.manifest_apply.npcs import npc_metadata
from backend.engine.rules.usual_scenes import usual_scenes
from backend.engine.turn.guardrails.world_rules import WorldRulesMixin
from backend.engine.world.world_schemas import WorldNPCSchema
from backend.models.world_entity import WorldEntity


def _npc(**overrides):
    values = {
        "id": "BAKER",
        "name": "Baker",
        "current_scene_id": "BAKERY",
        "moveable": True,
        "movement_type": "MOVABLE",
        "allowed_scenes": [],
        "metadata_json": {"usual_scenes": ["BAKERY", "MARKET"]},
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "Movable: usually in BAKERY, MARKET; may go elsewhere with a story reason"),
        (
            {"allowed_scenes": ["BAKERY", "MARKET", "INN"]},
            "Movable: usually in BAKERY, MARKET; allowed only in BAKERY, MARKET, INN",
        ),
        ({"metadata_json": None}, "Movable: Any scene"),
        ({"moveable": False, "movement_type": "STATIONARY"}, "Stationary"),
    ],
)
def test_movement_label_names_the_usual_scenes(overrides, expected):
    assert _movement_label(_npc(**overrides), "") == expected


@pytest.mark.parametrize(("allowed", "blocked"), [([], False), (["BAKERY"], True)])
def test_guardrail_only_enforces_allowed_scenes(allowed, blocked):
    # Arrange: CASTLE is not one of the usual scenes.
    host = SimpleNamespace(
        state=SimpleNamespace(entity_states={}),
        _npc_is_moveable=WorldRulesMixin._npc_is_moveable,
    )
    move = SimpleNamespace(to_scene_id="CASTLE")

    # Act
    violation = WorldRulesMixin._npc_move_violation(host, _npc(allowed_scenes=allowed), move)

    # Assert
    assert (violation is not None) is blocked


def test_usual_scenes_survive_blueprint_schema_and_manifest():
    # Arrange
    text = "[Scene: INN] Inn\nCozy.\n[NPC: BRAN] Bran\nin: INN\nmoves: yes\nusual_scenes: INN\n"

    # Act
    blueprint, issues = analyze_blueprint(text)
    npc = next(b for b in blueprint.blocks if b.kind == "npc")
    scenes = npc.fields["usual_scenes"].value
    generated = npc_metadata({"id": "BRAN", "usual_scenes": scenes})
    exported = npc_metadata({"id": "BRAN", "metadata_json": {"usual_scenes": ["inn", "INN", ""]}})

    # Assert
    assert issues == [] and blueprint.issues == []
    assert scenes == ["INN"] and "usual_scenes" in WorldNPCSchema.model_fields
    assert generated["usual_scenes"] == ["INN"]
    assert exported["usual_scenes"] == ["INN"]
    assert "usual_scenes" not in npc_metadata({"id": "GOBLIN"})


def test_validator_warns_about_unknown_and_forbidden_usual_scenes():
    # Arrange
    npc = {
        "id": "BAKER",
        "entity_type": "NPC",
        "allowed_scenes": ["BAKERY"],
        "metadata_json": {"usual_scenes": ["BAKERY", "MARKET", "NOPE"]},
    }
    payload = {"scenes": [{"id": "BAKERY"}, {"id": "MARKET"}], "npcs": [npc]}

    # Act
    findings = check_npc_usual_scenes(ValidationContext.from_payload(payload))

    # Assert
    assert [(f.code, f.context["scene_id"]) for f in findings] == [
        ("npc_usual_scene_not_allowed", "MARKET"),
        ("npc_usual_scene_missing", "NOPE"),
    ]


def test_ai_patch_sets_and_clears_usual_scenes():
    npc = WorldEntity(id="BAKER", entity_type="NPC", metadata_json={"memory_slots": 2})

    _patch_npc_fields(npc, {"usual_scenes": ["market"]})
    assert usual_scenes(npc.metadata_json) == ["MARKET"]

    _patch_npc_fields(npc, {"usual_scenes": []})
    assert npc.metadata_json == {"memory_slots": 2}


def test_import_drops_usual_scenes_the_adventure_does_not_have():
    # Arrange
    values = {"metadata_json": {"usual_scenes": ["INN", "CAVE"]}}
    warnings: list[str] = []

    # Act
    _drop_missing_references(values, _TemplateIds(scenes={"INN"}, entities={}), warnings)

    # Assert
    assert values["metadata_json"] == {"usual_scenes": ["INN"]}
    assert warnings == ["Removed usual scenes that do not exist in this adventure."]
