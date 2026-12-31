"""Item tags: normalization, script API, propagation, cloning, and zero token cost (#306)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_object_fields
from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.payload import _object_extras
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.api.routes.adventures.editing.world_crud import clone_editor_entity
from backend.api.routes.adventures.entity_transfer_service import (
    export_entity_bundle,
    import_entity_bundle,
)
from backend.engine.adventures.adventure_cloner import _clone_entities
from backend.engine.adventures.adventure_exporter import _normalize_exported_object_metadata
from backend.engine.adventures.entity_bundle import unpack_entity_bundle
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.interaction.location_context import build_location_context
from backend.engine.manifest_apply.objects import EFFECT_KEYS, object_metadata
from backend.engine.rules.item_tags import (
    ITEM_TAGS_KEY,
    MAX_ITEM_TAGS,
    has_item_tag,
    item_tags_of,
    normalize_item_tags,
    store_item_tags,
)
from backend.engine.scripting.context import GameContext
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


def test_item_tag_normalization_and_helpers() -> None:
    assert normalize_item_tags(
        "Food, stale bread, FOOD, bad!, " + ", ".join(f"t{i}" for i in range(20))
    ) == [
        "food",
        "stale-bread",
        *[f"t{i}" for i in range(MAX_ITEM_TAGS - 2)],
    ]
    assert normalize_item_tags(None) == []
    item = {"id": "LOAF", "metadata_json": {ITEM_TAGS_KEY: ["Food", "stale bread"]}}
    assert item_tags_of(item) == ["food", "stale-bread"]
    assert has_item_tag(item, "STALE BREAD") is True
    assert has_item_tag(item, "weapon") is False
    assert has_item_tag(item, "!!!") is False

    meta: dict = {ITEM_TAGS_KEY: ["food"]}
    store_item_tags(meta, [])
    assert ITEM_TAGS_KEY not in meta


def test_script_api_tags_lookup_inventory_and_clone() -> None:
    apple = {
        "id": "APPLE",
        "name": "Red Apple",
        "entity_type": "OBJECT",
        "item_type": "CONSUMABLE",
        "current_scene_id": "MARKET",
        "is_in_inventory": False,
        "metadata_json": {ITEM_TAGS_KEY: ["food", "fresh"]},
    }
    dagger = {
        "id": "DAGGER",
        "name": "Stolen Dagger",
        "entity_type": "OBJECT",
        "item_type": "WEAPON",
        "current_scene_id": "MARKET",
        "is_in_inventory": True,
        "metadata_json": {ITEM_TAGS_KEY: ["weapon", "stolen"]},
    }
    ruined_bread = {
        "id": "ASH_LOAF",
        "name": "Ash Loaf",
        "entity_type": "OBJECT",
        "item_type": "CONSUMABLE",
        "current_scene_id": "__DESTROYED__",
        "is_in_inventory": False,
        "metadata_json": {ITEM_TAGS_KEY: ["food"]},
    }
    ctx = GameContext(
        avatar_data={"name": "Aria", "inventory": [{"id": "DAGGER", "name": "Stolen Dagger"}]},
        current_scene_id="MARKET",
        entities={"APPLE": apple, "DAGGER": dagger, "ASH_LOAF": ruined_bread},
    )

    apple_proxy = ctx.objects.get("APPLE")
    tags = apple_proxy.tags
    assert tags == ["food", "fresh"]
    tags.append("mutated")
    assert apple_proxy.tags == ["food", "fresh"]
    assert apple_proxy.has_tag("FRESH") is True
    assert apple_proxy.has_tag("weapon") is False

    assert [o.id for o in ctx.objects.by_tag("food")] == ["APPLE"]
    assert [o.id for o in ctx.items.with_tag("Food")] == ["APPLE"]

    # Fallback lookup from world object metadata for minimal inventory entries
    assert [i["id"] for i in ctx.player.items_with_tag("STOLEN")] == ["DAGGER"]
    assert ctx.player.has_item_with_tag("weapon") is True
    assert ctx.player.has_item_with_tag("food") is False
    assert [i["id"] for i in ctx.inventory.with_tag("stolen")] == ["DAGGER"]
    assert ctx.inventory.has_with_tag("stolen") is True

    # Runtime clone keeps tags
    cloned = ctx.objects.clone("APPLE", scene_id="MARKET")
    assert cloned is not None
    assert cloned.has_tag("food") is True
    assert [o.id for o in ctx.objects.by_tag("food")] == ["APPLE", cloned.id]


def test_zero_token_cost_tags_omitted_from_prompts() -> None:
    secret_tag = "secret_shop_tag_xyz"
    item = {
        "id": "LOAF",
        "name": "Stale Loaf",
        "description": "Hard bread.",
        "item_type": "CONSUMABLE",
        "current_scene_id": "CELL",
        "spatial_position": None,
        "is_portable": True,
        "is_hidden": False,
        "is_in_inventory": False,
        "metadata_json": {ITEM_TAGS_KEY: [secret_tag]},
    }
    avatar = Avatar(name="Aria", inventory=[item], equipment={}, status_effects=[])
    sheet = MemoryManager.build_character_sheet(avatar)
    assert secret_tag not in sheet

    scene = SimpleNamespace(
        id="CELL", label="Cell", description="Stone cell.", decorative_objects=[]
    )
    loc = build_location_context(scene, [SimpleNamespace(**item, entity_type="OBJECT")], [])
    assert secret_tag not in loc


def test_schema_blueprint_and_export_round_trip() -> None:
    schema_obj = WorldObjectSchema(
        id="STALE_LOAF",
        name="Stale Loaf",
        item_type="CONSUMABLE",
        description="Hard bread.",
        start_scene_id="CELL",
        is_hidden=False,
        is_portable=True,
        spatial_position="on the table",
        tags=["Food", "Stale Bread"],
    )
    meta = object_metadata(schema_obj.model_dump(), {k: None for k in EFFECT_KEYS})
    assert meta[ITEM_TAGS_KEY] == ["food", "stale-bread"]

    bp = """
[Scene: CELL] Cell
A cold cell.

[Item: STALE_LOAF] Stale Bread Loaf
type: CONSUMABLE
in: CELL
tags: food, stale bread
heal: 5
"""
    blueprint, _missing = analyze_blueprint(bp)
    assert blueprint.errors == []
    manifest = {
        "adventure": {},
        "scenes": [{"id": "CELL"}],
        "npcs": [],
        "objects": [{"id": "STALE_LOAF"}],
        "exits": [],
    }
    apply_blueprint(manifest, blueprint)
    assert manifest["objects"][0][ITEM_TAGS_KEY] == ["food", "stale-bread"]

    exported = {
        "id": "STALE_LOAF",
        "item_type": "CONSUMABLE",
        "metadata_json": {ITEM_TAGS_KEY: ["Food", "stale bread"]},
    }
    _normalize_exported_object_metadata(exported)
    assert exported[ITEM_TAGS_KEY] == ["food", "stale-bread"]

    empty_exported = {
        "id": "PLAIN",
        "item_type": "TOOL",
        "metadata_json": {ITEM_TAGS_KEY: []},
    }
    _normalize_exported_object_metadata(empty_exported)
    assert ITEM_TAGS_KEY not in empty_exported


@pytest.mark.asyncio
async def test_editor_create_update_payload_clone_transfer_and_ai_fix(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        adv = AdventureTemplate(id="tpl-tags", title="Tags Adv", owner_id=user.id)
        adv_clone = AdventureTemplate(id="tpl-tags-clone", title="Tags Clone", owner_id=user.id)
        db.add_all([adv, adv_clone])
        db.add(WorldScene(id="CELL", template_id="tpl-tags", label="Cell", description="Cold."))
        db.add(
            WorldScene(id="CELL", template_id="tpl-tags-clone", label="Cell", description="Cold.")
        )
        await db.commit()

        ent = await create_template_entity(
            db,
            "tpl-tags",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="LOAF",
                scene_id="CELL",
                name="Stale Loaf",
                description="Hard bread.",
                item_type="CONSTRUCTABLE",
                tags=["Food", "Stale Bread"],
            ),
        )
        await db.commit()
        assert ent.metadata_json[ITEM_TAGS_KEY] == ["food", "stale-bread"]
        assert _object_extras(ent)[ITEM_TAGS_KEY] == ["food", "stale-bread"]

        # Update tags and clear tags
        await update_item(
            db,
            "tpl-tags",
            adv,
            ent,
            EntityUpdateRequest(target_type="object", target_id="LOAF", tags=["Stolen", "FOOD"]),
        )
        assert ent.metadata_json[ITEM_TAGS_KEY] == ["stolen", "food"]

        # Editor clone deep-copies tags
        clone_res = await clone_editor_entity("tpl-tags", "LOAF", db=db, current_user=user)
        cloned_ent = (
            (await db.execute(select(WorldEntity).where(WorldEntity.id == clone_res["new_id"])))
            .scalars()
            .first()
        )
        assert cloned_ent.metadata_json[ITEM_TAGS_KEY] == ["stolen", "food"]
        cloned_ent.metadata_json[ITEM_TAGS_KEY].append("only-clone")
        assert ent.metadata_json[ITEM_TAGS_KEY] == ["stolen", "food"]

        # Adventure clone deep-copies tags
        await _clone_entities(db, "tpl-tags", "tpl-tags-clone")
        await db.commit()
        adv_cloned_ent = (
            (
                await db.execute(
                    select(WorldEntity).where(
                        WorldEntity.template_id == "tpl-tags-clone", WorldEntity.id == "LOAF"
                    )
                )
            )
            .scalars()
            .first()
        )
        assert adv_cloned_ent.metadata_json[ITEM_TAGS_KEY] == ["stolen", "food"]

        # .twe bundle export/import preserves and normalizes tags
        raw_bundle = export_entity_bundle(adv, ent)
        bundle = unpack_entity_bundle(raw_bundle)
        imported = await import_entity_bundle(db, adv_clone, bundle, target_scene_id="CELL")
        imp_ent = (
            (
                await db.execute(
                    select(WorldEntity).where(
                        WorldEntity.template_id == "tpl-tags-clone",
                        WorldEntity.id == imported.entity_id,
                    )
                )
            )
            .scalars()
            .first()
        )
        assert imp_ent.metadata_json[ITEM_TAGS_KEY] == ["stolen", "food"]

        # AI fix patch updates and clears tags
        _patch_object_fields(ent, {"tags": ["Quest Key", "metal"]})
        assert ent.metadata_json[ITEM_TAGS_KEY] == ["quest-key", "metal"]
        _patch_object_fields(ent, {"tags": []})
        assert ITEM_TAGS_KEY not in ent.metadata_json

        # Empty update clears tags via editor
        await update_item(
            db,
            "tpl-tags",
            adv,
            ent,
            EntityUpdateRequest(target_type="object", target_id="LOAF", tags=[]),
        )
        assert ITEM_TAGS_KEY not in ent.metadata_json
