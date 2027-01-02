"""Item stacks on their way from the author into the game: editor, blueprint, manifest, bundle."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_object_fields
from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.payload import _object_extras
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.api.routes.adventures.entity_transfer_service import (
    export_entity_bundle,
    import_entity_bundle,
)
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_exporter import _normalize_exported_object_metadata
from backend.engine.adventures.entity_bundle import unpack_entity_bundle
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.manifest_apply.objects import EFFECT_KEYS, object_metadata
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

COINS = {
    "quantity": 5,
    "max": 99,
    "places": [
        {"at": "CELLAR", "quantity": 7, "hidden": False},
        {"at": "CHEST", "quantity": 20, "hidden": True},
    ],
}

# Example matches docs/world-builder-blueprint-manual.md
BLUEPRINT = """
[Scene: CELL] Cell
A cold cell.

[Item: COINS] Coin
in: CELL
type: PICKABLE
stack: 5 | max: 99 | at: CELLAR 7 | at: CHEST 20 hidden
on_stack_added_text: The coins clink.
on_stack_empty: tw.vars.set('broke', True)
"""


def _manifest() -> dict:
    return {
        "adventure": {},
        "scenes": [{"id": "CELL"}],
        "npcs": [],
        "objects": [{"id": "COINS"}],
        "exits": [],
    }


def test_blueprint_to_schema_to_metadata_to_export() -> None:
    blueprint, _missing = analyze_blueprint(BLUEPRINT)
    assert blueprint.errors == []
    manifest = _manifest()
    apply_blueprint(manifest, blueprint)
    coins = manifest["objects"][0]
    assert coins["stack"] == COINS

    schema = WorldObjectSchema(
        id="COINS",
        name="Coin",
        item_type="PICKABLE",
        description="Gold.",
        start_scene_id="CELL",
        is_hidden=False,
        is_portable=True,
        spatial_position="on the floor",
        stack=coins["stack"],
        on_stack_added_text=coins["on_stack_added_text"],
        on_stack_empty_script=coins["on_stack_empty_script"],
    )
    metadata = object_metadata(schema.model_dump(), {key: None for key in EFFECT_KEYS})
    assert metadata["stack"] == COINS
    assert metadata["on_stack_added_text"] == "The coins clink."

    exported = {"id": "COINS", "item_type": "PICKABLE", "metadata_json": metadata}
    _normalize_exported_object_metadata(exported)
    assert exported["stack"] == COINS
    assert exported["on_stack_empty_script"] == "tw.vars.set('broke', True)"


@pytest.mark.parametrize("line", ["many", "5 | cap: 3", "5 | at: CELLAR 7 9", "0"])
def test_blueprint_reports_a_malformed_stack(line: str) -> None:
    text = f"[Scene: CELL] Cell\nCold.\n\n[Item: COINS] Coin\nin: CELL\nstack: {line}\n"
    blueprint, _missing = analyze_blueprint(text)
    assert blueprint.errors


def test_validator_checks_places_and_types() -> None:
    def codes(item: dict) -> set[str]:
        payload = {
            "adventure": {"title": "T"},
            "scenes": [{"id": "CELL", "label": "Cell"}, {"id": "CELLAR", "label": "Cellar"}],
            "exits": [],
            "npcs": [
                {"id": "TRADER", "name": "Trader", "npc_type": "HUMANOID", "start_scene_id": "CELL"}
            ],
            "objects": [
                {
                    "id": "CHEST",
                    "name": "Chest",
                    "item_type": "CONTAINER",
                    "start_scene_id": "CELL",
                },
                {"id": "COINS", "name": "Coin", "start_scene_id": "CELL", **item},
            ],
        }
        return {f.code for f in validate_adventure(payload) if f.code.startswith("stack_")}

    trader = {"at": "TRADER", "quantity": 2}
    fine = {**COINS, "places": [*COINS["places"], trader]}
    assert codes({"item_type": "PICKABLE", "stack": fine}) == set()
    lost = {"quantity": 1, "places": [{"at": "NOWHERE", "quantity": 1}]}
    assert codes({"item_type": "PICKABLE", "stack": lost}) == {"stack_unknown_place"}
    assert codes({"item_type": "WEAPON", "stack": {"quantity": 3}}) == {"stack_unsupported_type"}
    charged = {"stack": {"quantity": 3}, "resource": {"label": "Oil", "max": 2, "current": 2}}
    assert codes({"item_type": "TOOL", **charged}) == {"stack_with_resource"}


async def _entity(db, template_id: str, entity_id: str) -> WorldEntity:
    query = select(WorldEntity).where(
        WorldEntity.template_id == template_id, WorldEntity.id == entity_id
    )
    return (await db.execute(query)).scalars().one()


@pytest.mark.asyncio
async def test_editor_create_update_bundle_and_ai_fix(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        adv = AdventureTemplate(id="tpl-stack", title="A", owner_id=user.id)
        other = AdventureTemplate(id="tpl-stack2", title="B", owner_id=user.id)
        db.add_all([adv, other])
        for template_id, scene_id in (
            ("tpl-stack", "CELL"),
            ("tpl-stack", "CELLAR"),
            ("tpl-stack2", "CELL"),
        ):
            db.add(
                WorldScene(id=scene_id, template_id=template_id, label=scene_id, description="Cold")
            )
        await db.commit()

        coins = await create_template_entity(
            db,
            "tpl-stack",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="COINS",
                scene_id="CELL",
                name="Coin",
                description="Gold.",
                item_type="PICKABLE",
                stack={"quantity": 5},
                on_stack_added_text="Clink.",
            ),
        )
        await db.commit()
        assert _object_extras(coins)["stack"]["quantity"] == 5
        assert coins.metadata_json["on_stack_added_text"] == "Clink."

        def update(**fields) -> EntityUpdateRequest:
            return EntityUpdateRequest(target_type="object", target_id="COINS", **fields)

        await update_item(db, "tpl-stack", adv, coins, update(stack=COINS))
        assert coins.metadata_json["stack"] == COINS
        assert coins.metadata_json["on_stack_added_text"] == "Clink."

        bundle = unpack_entity_bundle(export_entity_bundle(adv, coins))
        imported = await import_entity_bundle(db, other, bundle, target_scene_id="CELL")
        copy = await _entity(db, "tpl-stack2", imported.entity_id)
        assert copy.metadata_json["stack"] == {"quantity": 5, "max": 99, "places": []}
        assert any("stack places" in warning for warning in imported.warnings)

        _patch_object_fields(coins, {"stack": {"quantity": 9}})
        assert coins.metadata_json["stack"]["quantity"] == 9

        # Switching the quantity off takes its triggers along
        await update_item(db, "tpl-stack", adv, coins, update(stack={}))
        assert "stack" not in coins.metadata_json
        assert "on_stack_added_text" not in coins.metadata_json
