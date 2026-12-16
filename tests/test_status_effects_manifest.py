"""Tests for Phase 2: manifest 1.7.0, format upgrade, DB round-trip, and structural validator."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.core.adventure_format import CURRENT_VERSION
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.adventures.adventure_importer import AdventureTemplateImporter
from backend.engine.adventures.format_upgrade import (
    read_file_manifest,
    upgrade_file_bytes,
    upgrade_manifest,
)
from backend.engine.sessions.session_adventure import (
    build_session_snapshot,
    session_adventure_from_snapshot,
)
from backend.engine.world.world_manifest_applier import apply_manifest
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.engine.world.world_schemas import WorldManifesto
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.character_helpers import template_character
from tests.conftest import TestSessionLocal

POISON_DEF: dict[str, Any] = {
    "id": "POISONED",
    "name": "Poisoned",
    "description": "Venom courses through your veins.",
    "category": "poison",
    "icon": "biohazard",
    "color": "#22c55e",
    "duration_ticks": None,
    "tick_interval_ticks": 5,
    "max_ticks": None,
    "tick_mode": "time_ticks",
    "stacking": "refresh",
    "max_stacks": 1,
    "on_apply_effects": {"hp": -2},
    "tick_effects": {"hp": -5, "stamina": 0, "mana": 0},
    "stat_modifiers": {"dexterity": -1},
    "cure_tags": ["antidote", "panacea"],
    "gm_narration_hint": "The character looks pale from venom.",
    "on_apply_script": "tw.vars.set('poison_applied', True)",
    "on_tick_script": "tw.vars.set('poison_ticked', True)",
    "on_expire_script": "",
    "on_cure_script": "tw.vars.set('poison_cured', True)",
}

REGEN_DEF: dict[str, Any] = {
    "id": "REGENERATING",
    "name": "Regenerating",
    "description": "Warm vitality knits wounds.",
    "category": "buff",
    "duration_ticks": None,
    "tick_interval_ticks": 5,
    "max_ticks": 5,
    "tick_mode": "time_ticks",
    "stacking": "stack",
    "max_stacks": 3,
    "tick_effects": {"hp": 4},
}


def _manifest_160() -> dict[str, Any]:
    return {
        "format": "TaleWeaver",
        "version": "1.6.0",
        "adventure": {
            "title": "Legacy 1.6.0 Quest",
            "character_presets": [
                {
                    "id": "HERO",
                    "name": "Aric",
                    "role": "Scout",
                    "starting_inventory": [],
                    "starting_equipment": {},
                }
            ],
            "character_selection": {
                "mode": "fixed",
                "default_hero_id": "HERO",
                "roster_version": 2,
            },
        },
        "protagonist": {"name": "Aric"},
        "start_scene_id": "START",
        "scenes": [{"id": "START", "label": "Start", "description": "Begin."}],
        "exits": [],
        "npcs": [],
        "objects": [],
        "quests": [],
        "awards": [],
        "sequences": [{"id": "SEQ_1", "order": 1, "title": "Act I"}],
        "scripts": [],
    }


def _base_validation_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "adventure": {
            "id": "adv-val",
            "title": "Status Validation",
            "start_scene_id": "START",
            "rule_enforcement_mode": "rpg",
            "status_effects": [POISON_DEF],
        },
        "protagonist": {"id": "HERO", "name": "Hero"},
        "scenes": [{"id": "START", "label": "Start", "description": "Room."}],
        "exits": [],
        "npcs": [],
        "objects": [
            {
                "id": "ANTIDOTE",
                "entity_type": "OBJECT",
                "item_type": "CONSUMABLE",
                "name": "Emerald Antidote",
                "description": "Cures poison.",
                "current_scene_id": "START",
                "cure_tags": ["antidote"],
                "on_consume_script": "tw.narrate('Cured!')",
                "on_consume_text": "Bitterness clears your veins.",
            }
        ],
    }
    payload.update(overrides)
    return payload


# --- Format upgrade 1.6.0 -> 1.7.0 ---------------------------------------------------------


def test_upgrade_manifest_from_160_to_170_adds_empty_status_effects() -> None:
    # Arrange
    legacy = _manifest_160()

    # Act
    upgraded = upgrade_manifest(legacy)

    # Assert
    assert upgraded["version"] == CURRENT_VERSION == "1.7.0"
    assert upgraded["status_effects"] == []
    assert upgraded["adventure"]["character_presets"][0]["id"] == "HERO"
    assert upgrade_manifest(upgraded) == upgraded


def test_upgrade_file_bytes_preserves_adz_assets_on_160_to_170() -> None:
    # Arrange
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("adventure.adv", json.dumps(_manifest_160()))
        zf.writestr("assets/cover.png", b"png-bytes")

    # Act
    upgraded_bytes, original_version = upgrade_file_bytes(buf.getvalue(), is_adz=True)

    # Assert
    assert original_version == "1.6.0"
    manifest = read_file_manifest(upgraded_bytes, is_adz=True)
    assert manifest["version"] == "1.7.0"
    assert manifest["status_effects"] == []
    with zipfile.ZipFile(io.BytesIO(upgraded_bytes)) as zf:
        assert zf.read("assets/cover.png") == b"png-bytes"


# --- World generation schemas --------------------------------------------------------------


def test_world_schemas_accept_status_effects_and_consumable_triggers() -> None:
    # Arrange
    obj_data = {
        "id": "VIPER_VENOM",
        "name": "Viper Venom",
        "description": "Toxic vial.",
        "start_scene_id": "START",
        "spatial_position": "on the table",
        "item_type": "CONSUMABLE",
        "is_hidden": False,
        "is_portable": True,
        "apply_status_effects": [
            {"effect_id": "POISONED", "tick_interval_ticks": 5, "stacks": 1, "chance": 1.0}
        ],
        "cure_status_effects": [],
        "cure_categories": [],
        "cure_tags": [],
        "on_consume_script": "tw.narrate('Ouch!')",
        "on_consume_text": "It burns!",
    }

    # Act
    obj = WorldObjectSchema.model_validate(obj_data)
    manifest = WorldManifesto.model_validate(
        {
            "title": "Venom Lab",
            "teaser": "A lab.",
            "context": "Alchemical lab.",
            "plot": "Test potions.",
            "rules": "Standard.",
            "completed_condition": "Done.",
            "gameover_condition": "Dead.",
            "language": "English",
            "protagonist": {
                "name": "Tester",
                "role": "Alchemist",
                "description": "Tests things.",
                "goal": "Survive.",
                "character": "Curious.",
                "appearance": "lab coat",
                "hp": 100,
                "mana": 50,
                "stamina": 50,
                "starting_equipment": {},
            },
            "scenes": [
                {
                    "id": "START",
                    "name": "Lab",
                    "description": "A clean lab.",
                }
            ],
            "exits": [],
            "npcs": [],
            "objects": [obj_data],
            "sequences": [
                {
                    "id": "SEQ_1",
                    "order": 1,
                    "title": "Testing",
                    "description": "Test.",
                    "walkthrough": "Drink.",
                    "end_condition": "Win.",
                }
            ],
            "quests": [],
            "awards": [],
            "status_effects": [POISON_DEF, REGEN_DEF],
        }
    )

    # Assert
    assert obj.apply_status_effects[0].effect_id == "POISONED"
    assert [e.id for e in manifest.status_effects] == ["POISONED", "REGENERATING"]


# --- Export / Import round-trip & session snapshot -----------------------------------------


@pytest.mark.asyncio
async def test_export_import_round_trip_preserves_status_effects_and_consumables(
    setup_test_db, monkeypatch
) -> None:
    # Arrange
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_placeholder",
        AsyncMock(return_value="/data/placeholder.svg"),
    )
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        if user is None:
            user = User(username="status_rt_user", hashed_password="pw", role="user")
            db.add(user)
            await db.flush()
        src_id = "status-rt-src"
        dst_id = "status-rt-dst"
        db.add_all(
            [
                AdventureTemplate(
                    id=src_id,
                    title="Status RT",
                    owner_id=user.id,
                    rule_enforcement_mode="rpg",
                    age_rating=12,
                    status_effects=[POISON_DEF, REGEN_DEF],
                ),
                AdventureTemplate(
                    id=dst_id,
                    title="Status RT Copy",
                    owner_id=user.id,
                    rule_enforcement_mode="rpg",
                    age_rating=12,
                ),
                Avatar(user_id=user.id, template_id=src_id, name="Hero", hp=100, max_hp=100),
                WorldScene(id="START", template_id=src_id, label="Lab", description="Lab."),
                WorldEntity(
                    id="VIPER_VENOM",
                    template_id=src_id,
                    entity_type="OBJECT",
                    item_type="CONSUMABLE",
                    name="Viper Venom",
                    description="Toxic vial.",
                    current_scene_id="START",
                    metadata_json={
                        "apply_status_effects": [{"effect_id": "POISONED", "stacks": 1}],
                        "cure_tags": ["toxin"],
                        "on_consume_script": "tw.narrate('Bitter!')",
                        "on_consume_text": "Venom burns.",
                    },
                ),
                WorldEntity(
                    id="ANTIDOTE",
                    template_id=src_id,
                    entity_type="OBJECT",
                    item_type="CONSUMABLE",
                    name="Antidote",
                    description="Heals.",
                    current_scene_id="START",
                    metadata_json={
                        "cure_status_effects": ["POISONED"],
                        "cure_categories": ["poison"],
                        "cure_tags": ["antidote"],
                    },
                ),
            ]
        )
        await db.flush()
        await template_character(db, src_id)
        await db.commit()

        # Act: export .adv and .adz, apply to target, and verify session snapshot
        exported_adv = await AdventureExporter.build_full_manifest(db, src_id)
        exported_adz = await AdventureExporter.export_adz(db, src_id)
        await apply_manifest(db, dst_id, exported_adv, user=user)
        await db.commit()

        ok = await AdventureTemplateImporter.import_adz(
            db, exported_adz, owner_id=user.id, overwrite=True
        )
        assert ok is True
        imported_tpl = (
            await db.execute(
                select(AdventureTemplate).where(
                    AdventureTemplate.title == "Status RT",
                    AdventureTemplate.id != src_id,
                )
            )
        ).scalar_one()
        dst_tpl = await db.get(AdventureTemplate, dst_id)
        dst_venom = (
            await db.execute(
                select(WorldEntity).where(
                    WorldEntity.template_id == dst_id,
                    WorldEntity.id == "VIPER_VENOM",
                )
            )
        ).scalar_one()
        snap = build_session_snapshot(imported_tpl)
        sess_adv = session_adventure_from_snapshot(SessionState(session_id="s-1"), snap)

        # Assert
        assert exported_adv["version"] == "1.7.0"
        assert [e["id"] for e in exported_adv["status_effects"]] == ["POISONED", "REGENERATING"]
        venom_exp = next(o for o in exported_adv["objects"] if o["id"] == "VIPER_VENOM")
        assert venom_exp["apply_status_effects"][0]["effect_id"] == "POISONED"
        assert venom_exp["on_consume_script"] == "tw.narrate('Bitter!')"
        assert dst_tpl is not None
        assert [e["id"] for e in dst_tpl.status_effects or []] == ["POISONED", "REGENERATING"]
        assert dst_venom.metadata_json["apply_status_effects"][0]["effect_id"] == "POISONED"
        assert dst_venom.metadata_json["on_consume_text"] == "Venom burns."
        assert imported_tpl is not None
        assert [e["id"] for e in imported_tpl.status_effects or []] == ["POISONED", "REGENERATING"]
        assert sess_adv is not None
        assert [e["id"] for e in sess_adv.status_effects] == ["POISONED", "REGENERATING"]


@pytest.mark.asyncio
async def test_export_import_round_trip_without_status_effects(setup_test_db, monkeypatch) -> None:
    # Arrange
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_placeholder",
        AsyncMock(return_value="/data/placeholder.svg"),
    )
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        if user is None:
            user = User(username="empty_status_user", hashed_password="pw", role="user")
            db.add(user)
            await db.flush()
        src_id = "empty-status-src"
        db.add_all(
            [
                AdventureTemplate(
                    id=src_id,
                    title="No Status",
                    owner_id=user.id,
                    rule_enforcement_mode="rpg",
                    age_rating=12,
                ),
                Avatar(user_id=user.id, template_id=src_id, name="Hero", hp=100, max_hp=100),
                WorldScene(id="START", template_id=src_id, label="Start", description="Room."),
            ]
        )
        await db.flush()
        await template_character(db, src_id)
        await db.commit()

        # Act
        manifest = await AdventureExporter.build_full_manifest(db, src_id)
        adz_bytes = await AdventureExporter.export_adz(db, src_id)
        ok = await AdventureTemplateImporter.import_adz(
            db, adz_bytes, owner_id=user.id, overwrite=True
        )
        assert ok is True
        imported_tpl = (
            await db.execute(
                select(AdventureTemplate).where(
                    AdventureTemplate.title == "No Status",
                    AdventureTemplate.id != src_id,
                )
            )
        ).scalar_one()

        # Assert
        assert manifest["status_effects"] == []
        assert imported_tpl is not None
        assert imported_tpl.status_effects == []


# --- Structural validator ------------------------------------------------------------------


def test_validator_flags_unknown_consumable_status_effect() -> None:
    # Arrange
    payload = _base_validation_payload(
        objects=[
            {
                "id": "MYSTERY_FLASK",
                "entity_type": "OBJECT",
                "item_type": "CONSUMABLE",
                "name": "Mystery Flask",
                "description": "Strange potion.",
                "current_scene_id": "START",
                "apply_status_effects": [{"effect_id": "NON_EXISTENT"}],
                "cure_status_effects": ["MISSING_CURE"],
            }
        ]
    )

    # Act
    codes = [f.code for f in validate_adventure(payload)]

    # Assert
    assert codes.count("consumable_unknown_status_effect") == 2


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"tick_interval_ticks": 0},
        {"tick_interval_ticks": -5},
        {"duration_ticks": -1},
        {"max_ticks": 0},
        {"max_stacks": 0},
    ],
)
def test_validator_flags_invalid_status_effect_intervals(bad_fields: dict[str, Any]) -> None:
    # Arrange
    bad_effect = {**POISON_DEF, **bad_fields}
    payload = _base_validation_payload()
    payload["adventure"]["status_effects"] = [bad_effect]

    # Act
    codes = {f.code for f in validate_adventure(payload)}

    # Assert
    assert "status_effect_invalid_interval" in codes


def test_validator_warns_when_permanent_negative_effect_is_uncureable() -> None:
    # Arrange
    payload = _base_validation_payload(objects=[])

    # Act
    findings = validate_adventure(payload)

    # Assert
    assert any(
        f.code == "status_effect_uncureable_warning" and f.severity == "warn" for f in findings
    )


def test_validator_suppresses_uncureable_warning_when_script_cures() -> None:
    # Arrange
    payload = _base_validation_payload(
        objects=[],
        scripts=[
            {
                "id": "CURE_SHRINE",
                "trigger": "on_interact",
                "code": "tw.player.remove_status_effect('POISONED')",
            }
        ],
    )
    payload["adventure"]["scripts"] = payload["scripts"]

    # Act
    codes = {f.code for f in validate_adventure(payload)}

    # Assert
    assert "status_effect_uncureable_warning" not in codes


def test_validator_catches_sandbox_syntax_errors_in_status_and_consume_scripts() -> None:
    # Arrange
    broken_effect = {**POISON_DEF, "on_tick_script": "import os\ntw.narrate('bad')"}
    payload = _base_validation_payload()
    payload["adventure"]["status_effects"] = [broken_effect]
    payload["objects"][0]["on_consume_script"] = "def broken(:\n  pass"

    # Act
    syntax_errors = [f for f in validate_adventure(payload) if f.code == "script_syntax_error"]

    # Assert
    assert len(syntax_errors) == 2
    assert {f.location for f in syntax_errors} == {"status_effect:POISONED", "entity:ANTIDOTE"}
