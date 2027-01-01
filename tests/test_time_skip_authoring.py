"""TIME_SKIP items and resting rules from the World-Builder, blueprints and the editor."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_object_fields
from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.payload import _object_extras
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_exporter import _normalize_exported_object_metadata
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.interaction.location_context import _describe_object
from backend.engine.manifest_apply.adventure_meta import _apply_resting
from backend.engine.manifest_apply.objects import EFFECT_KEYS, is_portable_default, object_metadata
from backend.engine.rules.resting import rest_settings, switch_clock_on_for_time_skips
from backend.engine.world.resting_schemas import RestingSchema
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal

BED = {"options": [{"label": "Sleep for 6 hours", "duration": "6h"}]}
BLUEPRINT = """
[World] Inn
rest_command: no
rest_range: 1h .. 10h
rest_recovery: hp 10, stamina 20%
rest_effects: RESTED

[Scene: ROOM] Room
A quiet room.

[Bed: BED] Old Bed
in: ROOM
option: Sleep for 6 hours | 6h
option: until morning
rest_cures: TIRED

[Item: GLASS] Hourglass
in: ROOM
portable: yes
free_time: -12h .. 12h
"""


def _world(**adventure):
    return {
        "adventure": {
            "title": "Inn",
            "clock_enabled": True,
            "status_effects": [{"id": "RESTED", "name": "Rested"}],
            **adventure,
        },
        "scenes": [{"id": "ROOM", "label": "Room"}],
        "objects": [],
        "npcs": [],
        "exits": [],
    }


def _codes(manifest):
    codes = {finding.code for finding in validate_adventure(manifest)}
    return {code for code in codes if code.startswith(("time_skip", "rest_"))}


def test_a_blueprint_describes_beds_hourglasses_and_resting_rules():
    blueprint, _missing = analyze_blueprint(BLUEPRINT)
    assert blueprint.errors == []
    manifest = {**_world(), "objects": [{"id": "BED"}, {"id": "GLASS"}]}

    apply_blueprint(manifest, blueprint)

    bed, glass = manifest["objects"]
    assert bed["item_type"] == glass["item_type"] == "TIME_SKIP"
    assert [o["duration"] for o in bed["time_skip"]["options"]] == ["6h", "until morning"]
    assert bed["time_skip"]["effects"]["cure_status_effects"] == ["TIRED"]
    assert glass["time_skip"]["free_choice"] is True
    assert glass["time_skip"]["min_duration"] == "-12h"
    resting = manifest.get("resting") or manifest["adventure"]["resting"]
    settings = rest_settings({"resting": resting})
    assert settings.command_enabled is False and settings.max_duration == "10h"
    assert settings.effects["stamina_per_hour"] == 20


@pytest.mark.parametrize("line", ["free_time: 12h", "rest_recovery: luck 5", "option: Nap |"])
def test_unreadable_blueprint_values_are_reported(line):
    blueprint, _missing = analyze_blueprint(f"[Scene: A] A\nx\n\n[Bed: B] B\nin: A\n{line}\n")
    assert blueprint.errors


def test_a_generated_item_keeps_its_times_through_export():
    generated = WorldObjectSchema(
        id="BED",
        name="Bed",
        item_type="TIME_SKIP",
        description="A bed.",
        start_scene_id="ROOM",
        is_hidden=False,
        is_portable=False,
        spatial_position="by the wall",
        time_skip=BED,
    ).model_dump()
    metadata = object_metadata(generated, dict.fromkeys(EFFECT_KEYS))
    exported = {"id": "BED", "item_type": "TIME_SKIP", "metadata_json": dict(metadata)}
    _normalize_exported_object_metadata(exported)

    assert metadata["time_skip"]["options"] == BED["options"]
    assert exported["time_skip"] == metadata["time_skip"]
    assert "time_skip" not in (exported.get("metadata_json") or {})
    assert is_portable_default({"item_type": "TIME_SKIP"}) is False
    world = {"objects": [generated]}
    switch_clock_on_for_time_skips(world)
    assert world["clock_enabled"] is True


def test_generated_resting_rules_join_the_time_settings():
    resting = RestingSchema(command_enabled=False).model_dump()
    adventure = SimpleNamespace(time_config={"start_time": "08:00"})
    _apply_resting(SimpleNamespace(manifest={"adventure": {"resting": resting}}), adventure)
    assert adventure.time_config["start_time"] == "08:00"
    assert rest_settings(adventure.time_config).command_enabled is False


def test_the_validator_finds_items_that_cannot_work():
    def world(time_skip, **adventure):
        item = {"id": "BED", "name": "Bed", "item_type": "TIME_SKIP", "start_scene_id": "ROOM"}
        return {**_world(**adventure), "objects": [{**item, "time_skip": time_skip}]}

    assert _codes(world(BED)) == set()
    assert _codes(world(BED, clock_enabled=False)) == {"time_skip_without_clock"}
    off = {"resting": {"enabled": False}}
    assert _codes(world(BED, time_config=off)) == {"time_skip_without_clock"}
    assert _codes(world({})) == {"time_skip_empty"}
    assert _codes(world({"options": ["soon"]})) == {"time_skip_bad_duration"}
    reversed_range = {"free_choice": True, "min_duration": "5h", "max_duration": "1h"}
    assert _codes(world(reversed_range)) == {"time_skip_bad_range"}
    sets = {**BED, "effects": {"apply_status_effects": ["RESTED", "GHOSTLY"]}}
    assert _codes(world(sets)) == {"rest_unknown_status_effect"}


def test_the_game_master_sees_the_offer():
    item = SimpleNamespace(
        id="BED",
        name="Bed",
        description="",
        spatial_position="",
        is_hidden=False,
        item_type="TIME_SKIP",
        metadata_json={"time_skip": BED},
    )
    assert "[Skips time: 6h (Sleep for 6 hours);" in _describe_object(item, "full")


@pytest.mark.asyncio
async def test_the_editor_creates_changes_and_drops_a_time_skip(auth_client, setup_test_db):
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        adventure = AdventureTemplate(id="tpl-bed", title="Inn", owner_id=user.id)
        db.add(adventure)
        db.add(WorldScene(id="ROOM", template_id="tpl-bed", label="Room", description="Quiet."))
        await db.commit()
        item = await create_template_entity(
            db,
            "tpl-bed",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="BED",
                scene_id="ROOM",
                name="Bed",
                description="A bed.",
                item_type="TIME_SKIP",
                time_skip=BED,
            ),
        )
        await db.commit()
        assert item.is_portable is False
        assert _object_extras(item)["time_skip"]["options"] == BED["options"]

        async def update(**fields):
            request = EntityUpdateRequest(target_type="object", target_id="BED", **fields)
            await update_item(db, "tpl-bed", adventure, item, request)
            return item.metadata_json.get("time_skip")

        assert (await update(name="Big Bed"))["options"] == BED["options"]
        assert (await update(time_skip={"free_choice": True}))["free_choice"] is True
        _patch_object_fields(item, {"time_skip": BED})
        assert item.metadata_json["time_skip"]["options"] == BED["options"]
        assert await update(item_type="DEFAULT") is None
