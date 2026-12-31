"""A switch block on an item of any type survives editor saves, export, import and clone (#303)."""

from copy import deepcopy
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest
from backend.engine.adventures.adventure_cloner import _clone_entities
from backend.engine.adventures.adventure_exporter import (
    AdventureExporter,
    _normalize_exported_object_metadata,
)
from backend.engine.world.world_manifest_applier import apply_manifest
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

SOURCE_ID = "switch-source"
TARGET_ID = "switch-target"
SWITCH = {
    "states": ["DIM", "BRIGHT"],
    "state_labels": {"DIM": "Faint glow"},
    "initial_state": "DIM",
    "disabled_states": [],
    "status_text": "It hums.",
    "transitions": [{"from": "DIM", "to": "BRIGHT", "script": "tw.vars.set('lit', True)"}],
    "outcomes": [],
    "on_success_script": "tw.vars.set('flipped', True)",
    "on_failure_script": "tw.vars.set('stuck', True)",
}
SCRIPTS = {key: SWITCH[key] for key in ("on_success_script", "on_failure_script")}
# What the item dialog sends along for every object, whatever its type.
DIALOG_SWITCH_FIELDS = {
    "switch_states": ["OFF", "ON"],
    "switch_state_labels": {},
    "switch_initial_state": "OFF",
    "switch_disabled_states": [],
    "switch_status_text": "",
    "switch_transitions": [],
    "on_success_script": "",
    "on_failure_script": "",
}


def _item(item_type: str, template_id: str = SOURCE_ID) -> WorldEntity:
    return WorldEntity(
        id="GLOW_RING",
        template_id=template_id,
        entity_type="OBJECT",
        name="Glow Ring",
        description="A ring with a tiny crystal.",
        current_scene_id="CAVE",
        item_type=item_type,
        metadata_json={"switch": deepcopy(SWITCH), **SCRIPTS},
    )


async def _update(item: WorldEntity, **fields) -> None:
    payload = EntityUpdateRequest(target_type="object", target_id=item.id, **fields)
    await update_item(AsyncMock(), SOURCE_ID, AsyncMock(), item, payload)


@pytest.mark.parametrize("item_type", ["WEARABLE", "WEAPON", "READABLE", "CONTAINER", "DEFAULT"])
async def test_unrelated_edit_keeps_the_switch(item_type: str) -> None:
    # Arrange
    item = _item(item_type)

    # Act
    await _update(item, item_type=item_type, spatial_position="On a shelf")

    # Assert
    assert item.metadata_json["switch"] == SWITCH
    assert {key: item.metadata_json[key] for key in SCRIPTS} == SCRIPTS


async def test_change_between_other_types_keeps_the_switch() -> None:
    # Arrange
    item = _item("WEARABLE")

    # Act
    await _update(item, item_type="DEFAULT")

    # Assert
    assert item.metadata_json["switch"] == SWITCH


@pytest.mark.parametrize("item_type", ["SWITCH", "CONTAINER_SWITCH"])
async def test_switch_turned_into_recipe_drops_its_switch(item_type: str) -> None:
    # Arrange
    item = _item(item_type)

    # Act
    await _update(item, item_type="CONSTRUCTABLE", **DIALOG_SWITCH_FIELDS)

    # Assert
    assert not {"switch", *SCRIPTS} & item.metadata_json.keys()


async def test_disabling_switch_states_on_wearable_drops_its_switch() -> None:
    # Arrange
    item = _item("WEARABLE")

    # Act
    await _update(item, item_type="WEARABLE", switch_states=[])

    # Assert
    assert not {"switch", *SCRIPTS} & item.metadata_json.keys()


def test_export_drops_stray_switch_fields_without_a_switch() -> None:
    # Arrange: leftovers of an item that once was a switch
    exported = {
        "item_type": "WEARABLE",
        "metadata_json": {"switch_states": ["OFF", "ON"], "switch_state_labels": {}, **SCRIPTS},
    }

    # Act
    _normalize_exported_object_metadata(exported)

    # Assert
    assert "metadata_json" not in exported


async def _seed(db) -> None:
    user = (await db.execute(select(User).limit(1))).scalars().first()
    db.add_all(
        AdventureTemplate(
            id=template_id, title=template_id, owner_id=user.id, rule_enforcement_mode="rpg"
        )
        for template_id in (SOURCE_ID, TARGET_ID)
    )
    db.add(WorldScene(id="CAVE", template_id=SOURCE_ID, label="Cave", description="Damp."))
    db.add(_item("WEARABLE"))
    await db.commit()


async def _copied_metadata() -> dict:
    async with TestSessionLocal() as db:
        query = select(WorldEntity).where(
            WorldEntity.template_id == TARGET_ID, WorldEntity.name == "Glow Ring"
        )
        return (await db.execute(query)).scalars().one().metadata_json


async def test_switch_survives_export_and_import(auth_client, setup_test_db, monkeypatch) -> None:
    # Arrange
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_placeholder",
        AsyncMock(return_value="/data/placeholder.svg"),
    )
    async with TestSessionLocal() as db:
        await _seed(db)

        # Act
        manifest = await AdventureExporter.build_full_manifest(db, SOURCE_ID)
        await apply_manifest(db, TARGET_ID, manifest)

    # Assert
    metadata = await _copied_metadata()
    assert metadata["switch"] == SWITCH
    assert {key: metadata[key] for key in SCRIPTS} == SCRIPTS


async def test_switch_survives_clone(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        # Arrange
        await _seed(db)

        # Act
        await _clone_entities(db, SOURCE_ID, TARGET_ID)
        await db.commit()

    # Assert
    assert (await _copied_metadata())["switch"] == SWITCH
