"""The GM context fields survive authoring: blueprint keys, World-Builder schema, manifest apply,
validation (premise, chapter ``gm_brief``, quest / award ``sequence_id``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.gm_context import check_chapter_refs, check_premise
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.blueprint.converters import chapter_ref
from backend.engine.blueprint.prompt import blueprint_sequences
from backend.engine.world.world_generator import WorldGenerator
from backend.engine.world.world_schemas import (
    AwardTemplateSchema,
    QuestSchema,
    SequenceSchema,
    WorldManifesto,
)
from backend.models.adventure_template import AdventureTemplate
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

BLUEPRINT = """A diver returns to her harbour town.

[World]
plot: The mayor sinks the boats for the insurance.
premise: A rainy harbour town; {hero} must find out who sinks the boats.

[Scene: DOCK] Dock
Wet planks.

[Sequence] Arrival
description: The ferry docks at dusk.
brief: The harbour master lies about the logbook.
end: The logbook is found.

[Sequence] The Wreck
description: A trawler lies on the rocks.
secret: The hull was cut.
end: The cut is found.

[Sidequest: NET] Raise the net
chapter: 2
goal: Raise the net.

[Award: DIVER] Deep diver
chapter: SEQ_1
requires: Dive twice.
"""


def test_chapter_ref_accepts_numbers_and_ids():
    # Act / Assert
    assert chapter_ref("2") == "SEQ_2"
    assert chapter_ref("Chapter 3") == "SEQ_3"
    assert chapter_ref("seq_wreck") == "SEQ_WRECK"


def test_blueprint_keys_reach_the_manifest():
    # Arrange
    blueprint, _missing = analyze_blueprint(BLUEPRINT)
    manifest: dict[str, Any] = {
        "scenes": [{"id": "DOCK", "label": "Dock", "description": "Wet planks."}],
        "sequences": [
            {"id": "SEQ_1_ARRIVAL", "order": 1, "title": "Arrival"},
            {"id": "SEQ_2_WRECK", "order": 2, "title": "The Wreck"},
        ],
        "quests": [{"id": "NET", "title": "Raise the net"}],
        "awards": [{"key": "DIVER", "title": "Deep diver"}],
    }

    # Act
    violations = apply_blueprint(manifest, blueprint)

    # Assert
    assert not [i for i in blueprint.issues if i.severity == "error"]
    assert violations == []
    assert manifest["premise"].startswith("A rainy harbour town")
    assert manifest["sequences"][0]["gm_brief"] == "The harbour master lies about the logbook."
    assert manifest["sequences"][1]["gm_brief"] == "The hull was cut."
    # Numbered chapter references follow the generated chapter ids.
    assert manifest["quests"][0]["sequence_id"] == "SEQ_2_WRECK"
    assert manifest["awards"][0]["sequence_id"] == "SEQ_1_ARRIVAL"
    assert blueprint_sequences(blueprint)[1]["gm_brief"] == "The hull was cut."


def test_world_builder_schema_accepts_the_fields():
    # Act
    sequence = SequenceSchema(id="S1", order=1, title="A", gm_brief="Secret.")
    quest = QuestSchema(
        id="Q", title="T", description="D", goal="G", exp_reward=1, status="open", sequence_id="S1"
    )
    award = AwardTemplateSchema(
        key="A", title="T", description="D", tier="bronze", requirement="R", sequence_id="S1"
    )

    # Assert
    assert sequence.gm_brief == "Secret."
    assert quest.sequence_id == "S1"
    assert award.sequence_id == "S1"
    assert "premise" in WorldManifesto.model_fields


async def test_manifest_apply_keeps_brief_and_chapter_refs(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Brief Kept", origin_id="orig-brief-1")
    manifest["adventure"]["premise"] = "A harbour town."
    manifest["sequences"] = [
        {"id": "S1", "order": 1, "title": "Arrival", "gm_brief": "The logbook is forged."}
    ]
    manifest["quests"] = [
        {
            "id": "Q1",
            "title": "Net",
            "description": "d",
            "goal": "g",
            "exp_reward": 5,
            "sequence_id": "S1",
        }
    ]
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("b.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    templates = (await auth_client.get("/api/adventures/templates")).json()
    template_id = next(t for t in templates if t["title"] == "Brief Kept")["template_id"]

    # Act
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    db_session.expire_all()
    stored = (
        await db_session.execute(
            select(AdventureTemplate).where(AdventureTemplate.id == template_id)
        )
    ).scalar_one()

    # Assert
    assert stored.premise == "A harbour town."
    assert stored.sequences[0]["gm_brief"] == "The logbook is forged."
    assert stored.quests[0]["sequence_id"] == "S1"


def _ctx(adventure: dict[str, Any]) -> ValidationContext:
    return ValidationContext.from_payload({"adventure": adventure})


def test_validator_warns_about_a_missing_premise_and_bad_chapter_refs():
    # Arrange
    adventure = {
        "plot": "Whole arc.",
        "sequences": [{"id": "S1"}],
        "quests": [{"id": "Q1", "sequence_id": "S9"}, {"id": "Q2", "sequence_id": "S1"}],
        "awards": [{"key": "A1", "sequence_id": "S9"}],
    }

    # Act
    premise_findings = check_premise(_ctx(adventure))
    ref_findings = check_chapter_refs(_ctx(adventure))
    with_premise = check_premise(_ctx({**adventure, "premise": "Frame."}))

    # Assert
    assert [f.code for f in premise_findings] == ["premise_missing"]
    assert with_premise == []
    assert sorted(f.code for f in ref_findings) == [
        "award_chapter_missing",
        "quest_chapter_missing",
    ]
