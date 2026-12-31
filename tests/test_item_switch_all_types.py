"""Switch states work on every non-CONSTRUCTABLE item type (#304)."""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.api.routes.adventures.unlock_service import resolve_switch_flip
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.entities import (
    check_switch_state_consistency,
    check_switch_state_ids,
)
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.interaction.location_context import build_location_context
from backend.engine.interaction.switch_states import has_switch_config
from backend.engine.manifest_apply.objects import object_metadata
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.sessions.sheet_snapshot import _sync_equipment, _sync_inventory
from backend.engine.turn.guardrails.manager import TurnGuardrailsManager
from backend.engine.turn.turn_interactions import TurnInteractionsManager
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

LANTERN_SWITCH = {
    "states": ["UNLIT", "LIT"],
    "state_labels": {"UNLIT": "Unlit", "LIT": "Lit"},
    "initial_state": "UNLIT",
    "disabled_states": [],
    "status_text": "Smells faintly of oil.",
    "transitions": [
        {
            "from": "UNLIT",
            "to": "LIT",
            "gates": {"item": "MATCHES", "code": "", "rule": "", "expression": ""},
            "fail_message": "You need a match.",
        }
    ],
    "outcomes": [
        {
            "on_state": "LIT",
            "effects": [{"type": "story_flag", "target_id": "", "key": "LANTERN_LIT"}],
        }
    ],
    "on_success_script": "tw.vars.set('lantern_lit', True)",
    "on_failure_script": "",
}


def _make_item(item_type: str = "TOOL", item_id: str = "BRASS_LANTERN", **kwargs) -> WorldEntity:
    return WorldEntity(
        id=item_id,
        template_id="tpl-sw",
        entity_type="OBJECT",
        name="Brass Lantern",
        description="A heavy lantern.",
        current_scene_id="CAVE",
        item_type=item_type,
        is_portable=True,
        metadata_json={"switch": deepcopy(LANTERN_SWITCH), **kwargs.pop("meta", {})},
        **kwargs,
    )


def test_has_switch_config_excludes_constructable() -> None:
    assert has_switch_config(_make_item("TOOL")) is True
    assert has_switch_config(_make_item("WEARABLE")) is True
    assert has_switch_config({"item_type": "SWITCH"}) is True
    assert has_switch_config({"item_type": "CONTAINER_SWITCH"}) is True
    assert has_switch_config(_make_item("CONSTRUCTABLE")) is False
    assert has_switch_config({"item_type": "TOOL", "metadata_json": {}}) is False


async def test_editor_update_enables_edits_and_disables_switch_on_regular_item() -> None:
    item = _make_item("TOOL")
    item.metadata_json = {}

    # Enable switch on a TOOL
    enable_payload = EntityUpdateRequest(
        target_type="object",
        target_id=item.id,
        item_type="TOOL",
        switch_states=["UNLIT", "LIT"],
        switch_state_labels={"UNLIT": "Unlit", "LIT": "Lit"},
        switch_initial_state="UNLIT",
        switch_status_text="Dry wick.",
        switch_transitions=[],
    )
    await update_item(AsyncMock(), "tpl-sw", AsyncMock(), item, enable_payload)
    assert item.metadata_json["switch"]["states"] == ["UNLIT", "LIT"]
    assert item.metadata_json["switch"]["status_text"] == "Dry wick."

    # Partial unrelated edit keeps switch
    partial_payload = EntityUpdateRequest(
        target_type="object",
        target_id=item.id,
        spatial_position="On the table",
    )
    await update_item(AsyncMock(), "tpl-sw", AsyncMock(), item, partial_payload)
    assert item.metadata_json["switch"]["states"] == ["UNLIT", "LIT"]

    # Explicit empty switch_states removes switch
    disable_payload = EntityUpdateRequest(
        target_type="object",
        target_id=item.id,
        item_type="TOOL",
        switch_states=[],
    )
    await update_item(AsyncMock(), "tpl-sw", AsyncMock(), item, disable_payload)
    assert "switch" not in item.metadata_json


async def test_editor_update_constructable_drops_switch() -> None:
    item = _make_item("CONSTRUCTABLE")
    payload = EntityUpdateRequest(
        target_type="object",
        target_id=item.id,
        item_type="CONSTRUCTABLE",
        switch_states=["OFF", "ON"],
        switch_initial_state="OFF",
    )
    await update_item(AsyncMock(), "tpl-sw", AsyncMock(), item, payload)
    assert "switch" not in item.metadata_json


async def test_editor_create_validates_switch_and_strips_constructable(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(AdventureTemplate(id="tpl-create-sw", title="Create SW", owner_id=user.id))
        db.add(
            WorldScene(id="CAVE", template_id="tpl-create-sw", label="Cave", description="Dark.")
        )
        await db.commit()

        created = await create_template_entity(
            db,
            "tpl-create-sw",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="HANDCUFFS",
                scene_id="CAVE",
                name="Handcuffs",
                description="Steel cuffs.",
                item_type="WEARABLE",
                metadata_json={
                    "switch": {
                        "states": ["LOCKED", "UNLOCKED"],
                        "initial_state": "LOCKED",
                    }
                },
            ),
        )
        assert created.metadata_json["switch"]["states"] == ["LOCKED", "UNLOCKED"]

        recipe = await create_template_entity(
            db,
            "tpl-create-sw",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="LANTERN_RECIPE",
                scene_id="CAVE",
                name="Lantern recipe",
                description="Recipe.",
                item_type="CONSTRUCTABLE",
                metadata_json={"switch": {"states": ["OFF", "ON"], "initial_state": "OFF"}},
            ),
        )
        assert "switch" not in recipe.metadata_json


def test_schema_to_manifest_applier_keeps_switch_on_non_switch_type() -> None:
    obj = WorldObjectSchema(
        id="BRASS_LANTERN",
        name="Brass Lantern",
        description="A heavy lantern.",
        start_scene_id="CAVE",
        spatial_position="On a stone ledge.",
        is_hidden=False,
        is_portable=True,
        item_type="TOOL",
        switch_states=["UNLIT", "LIT"],
        switch_state_labels=[{"state": "UNLIT", "label": "Dark"}],
        switch_initial_state="UNLIT",
        switch_status_text="Needs oil.",
    )
    meta = object_metadata(
        obj.model_dump(), {"hp_change": None, "stamina_change": None, "mana_change": None}
    )
    assert meta["switch"]["states"] == ["UNLIT", "LIT"]
    assert meta["switch"]["state_labels"] == {"UNLIT": "Dark"}
    assert "discovery_visibility" not in meta


def test_blueprint_keeps_explicit_type_with_switch_states() -> None:
    bp = """
[Scene: LIVING_ROOM] Living Room
A cozy room.

[Item: LANTERN] Brass Lantern
type: TOOL
in: LIVING_ROOM
states: UNLIT=Unlit, LIT=Lit
initial: UNLIT
"""
    blueprint, missing = analyze_blueprint(bp)
    assert blueprint.errors == []
    assert missing == []
    manifest: dict = {"scenes": [{"id": "LIVING_ROOM"}], "objects": [{"id": "LANTERN"}]}
    apply_blueprint(manifest, blueprint)
    lantern = manifest["objects"][0]
    assert lantern["item_type"] == "TOOL"
    assert lantern["switch_states"] == ["UNLIT", "LIT"]
    assert lantern["switch_state_labels"] == {"UNLIT": "Unlit", "LIT": "Lit"}
    assert lantern["switch_initial_state"] == "UNLIT"


def test_world_validation_checks_non_switch_items_with_switch_states() -> None:
    bad_item = {
        "id": "GLOW_CHARM",
        "entity_type": "OBJECT",
        "item_type": "WEARABLE",
        "name": "Glow Charm",
        "switch_states": ["BAD STATE ID!!!", "OK"],
        "switch_initial_state": "MISSING",
        "switch_state_labels": {"OK": "A very long label that exceeds twenty characters"},
    }
    ctx = ValidationContext.from_payload(
        {
            "adventure": {},
            "scenes": [],
            "exits": [],
            "objects": [bad_item],
        }
    )
    codes = {f.code for f in check_switch_state_consistency(ctx)}
    id_codes = {f.code for f in check_switch_state_ids(ctx)}
    assert "switch_unreachable_state" in codes
    assert "switch_invalid_state_id" in id_codes
    assert "switch_state_label_too_long" in id_codes


def test_location_context_includes_switch_state_for_any_non_recipe_item() -> None:
    scene = SimpleNamespace(
        id="CAVE", label="Cave", description="Dark cave.", decorative_objects=[]
    )
    lantern = _make_item("TOOL")
    lantern.current_switch_state = "LIT"
    recipe = _make_item("CONSTRUCTABLE", item_id="RECIPE_X")

    concise = build_location_context(scene, [lantern, recipe], [], detail_level="concise")
    assert '[Current State: LIT "Lit"]' in concise
    assert "→LIT(item:MATCHES)" in concise
    assert (
        "RECIPE_X" not in concise
        or "[Current State:" not in concise.split("RECIPE_X")[1].split("\n")[0]
    )


def test_character_sheet_prompt_includes_switch_state_only_for_switch_items() -> None:
    lantern_dict = {
        "id": "BRASS_LANTERN",
        "name": "Brass Lantern",
        "item_type": "TOOL",
        "metadata_json": {"switch": deepcopy(LANTERN_SWITCH)},
    }
    cuffs_dict = {
        "id": "HANDCUFFS",
        "name": "Handcuffs",
        "item_type": "WEARABLE",
        "wearable_slots": ["Hands"],
        "metadata_json": {
            "switch": {
                "states": ["LOCKED", "UNLOCKED"],
                "state_labels": {"LOCKED": "Locked tight"},
                "initial_state": "LOCKED",
            }
        },
    }
    plain_dict = {"id": "APPLE", "name": "Apple", "item_type": "CONSUMABLE"}
    avatar = Avatar(
        name="Hero",
        inventory=[lantern_dict, plain_dict],
        equipment={"Hands": cuffs_dict},
        status_effects=[],
    )
    overrides = {"BRASS_LANTERN": {"switch_state": "LIT"}}

    pass1 = MemoryManager.build_character_sheet(
        avatar, entity_states=overrides, include_switch_states=True
    )
    assert pass1["inventory"][0]["switch_state"] == "LIT"
    assert pass1["inventory"][0]["switch_states"] == ["UNLIT", "LIT"]
    assert "switch_state" not in pass1["inventory"][1]
    assert "switch_states" not in pass1["inventory"][1]
    assert pass1["equipment"]["Hands"]["switch_state"] == "LOCKED"
    assert pass1["equipment"]["Hands"]["switch_states"] == ["LOCKED", "UNLOCKED"]

    pass2 = MemoryManager.build_character_sheet(
        avatar, entity_states=overrides, include_switch_states=False
    )
    assert pass2["inventory"][0]["switch_state"] == 'LIT "Lit"'
    assert "switch_states" not in pass2["inventory"][0]
    assert pass2["equipment"]["Hands"]["switch_state"] == 'LOCKED "Locked tight"'
    assert "switch_state" not in pass2["inventory"][1]


def test_sheet_snapshot_syncs_live_switch_state_for_inventory_and_equipment() -> None:
    lantern = {
        "id": "BRASS_LANTERN",
        "name": "Brass Lantern",
        "item_type": "TOOL",
        "metadata_json": {"switch": deepcopy(LANTERN_SWITCH)},
    }
    cuffs = {
        "id": "HANDCUFFS",
        "name": "Handcuffs",
        "item_type": "WEARABLE",
        "metadata_json": {"switch": {"states": ["LOCKED", "UNLOCKED"], "initial_state": "LOCKED"}},
    }
    avatar = Avatar(name="Hero", inventory=[lantern], equipment={"Hands": cuffs})
    states = {
        "BRASS_LANTERN": {
            "switch_state": "LIT",
            "disabled_switch_states": ["UNLIT"],
            "switch_status_text": "Burning steadily.",
        },
        "HANDCUFFS": {"switch_state": "UNLOCKED"},
    }
    inv = _sync_inventory(avatar, {}, {}, states)
    eq = _sync_equipment(avatar, {}, {}, states)
    assert inv[0]["switch_state"] == "LIT"
    assert inv[0]["disabled_switch_states"] == ["UNLIT"]
    assert inv[0]["switch_status_text"] == "Burning steadily."
    assert eq["Hands"]["switch_state"] == "UNLOCKED"


async def test_export_lifts_switch_fields_for_non_switch_and_drops_for_recipe(
    auth_client,
    setup_test_db,
) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(AdventureTemplate(id="tpl-exp-sw", title="Exp SW", owner_id=user.id))
        db.add(WorldScene(id="CAVE", template_id="tpl-exp-sw", label="Cave", description="Dark."))
        lantern = _make_item("TOOL", item_id="BRASS_LANTERN")
        lantern.template_id = "tpl-exp-sw"
        recipe = _make_item("CONSTRUCTABLE", item_id="RECIPE_SW")
        recipe.template_id = "tpl-exp-sw"
        db.add_all([lantern, recipe])
        await db.commit()

        manifest = await AdventureExporter.build_full_manifest(db, "tpl-exp-sw")

    by_id = {o["id"]: o for o in manifest["objects"]}
    exported_lantern = by_id["BRASS_LANTERN"]
    assert exported_lantern["switch_states"] == ["UNLIT", "LIT"]
    assert exported_lantern["switch_state_labels"] == {"UNLIT": "Unlit", "LIT": "Lit"}
    assert exported_lantern["switch_initial_state"] == "UNLIT"
    assert exported_lantern["switch_status_text"] == "Smells faintly of oil."
    assert "switch" not in exported_lantern.get("metadata_json", {})

    exported_recipe = by_id["RECIPE_SW"]
    assert "switch_states" not in exported_recipe
    assert "switch" not in exported_recipe.get("metadata_json", {})


async def test_resolve_switch_flip_and_guardrail_cover_non_switch_items(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(AdventureTemplate(id="tpl-rt-sw", title="RT SW", owner_id=user.id))
        avatar = Avatar(
            user_id=user.id,
            template_id="tpl-rt-sw",
            name="Hero",
            inventory=[],
            equipment={},
            status_effects=[],
        )
        db.add(avatar)
        await db.flush()
        state = SessionState(
            session_id="sess-rt-sw",
            user_id=user.id,
            template_id="tpl-rt-sw",
            avatar_id=avatar.id,
            current_scene_id="CAVE",
            entity_states={},
        )
        db.add(state)
        lantern = _make_item("TOOL", item_id="BRASS_LANTERN")
        lantern.template_id = None
        lantern.session_id = "sess-rt-sw"
        recipe = _make_item("CONSTRUCTABLE", item_id="RECIPE_SW")
        recipe.template_id = None
        recipe.session_id = "sess-rt-sw"
        db.add_all([lantern, recipe])
        await db.commit()

        flip = await resolve_switch_flip(db, state, "BRASS_LANTERN", "LIT")
        assert flip.entity.id == "BRASS_LANTERN"
        assert flip.target_state == "LIT"

        with pytest.raises(HTTPException) as exc:
            await resolve_switch_flip(db, state, "RECIPE_SW", "LIT")
        assert exc.value.status_code == 404

        guardrails = TurnGuardrailsManager(
            SimpleNamespace(
                db=db,
                game_id="sess-rt-sw",
                state=state,
                avatar=avatar,
            )
        )
        assert (await guardrails._load_switch("BRASS_LANTERN")).id == "BRASS_LANTERN"
        assert await guardrails._load_switch("RECIPE_SW") is None
        assert "LANTERN_LIT" in await guardrails._get_switch_story_flags()


def test_switch_in_reach_includes_equipped_items() -> None:
    cuffs = _make_item("WEARABLE", item_id="HANDCUFFS")
    cuffs.current_scene_id = "OTHER_SCENE"
    cuffs.is_in_inventory = False
    manager = SimpleNamespace(
        state=SimpleNamespace(current_scene_id="CAVE", entity_states={}),
        avatar=SimpleNamespace(inventory=[], equipment={"Hands": {"id": "HANDCUFFS"}}),
    )
    interactions = TurnInteractionsManager(manager)
    assert interactions._switch_in_reach(cuffs, {}) is True
