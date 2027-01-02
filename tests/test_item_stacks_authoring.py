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


async def _holder_world(db) -> None:
    """COINS start in the cell; RUBY starts in the chest; a trader stands in the cellar."""
    user = (await db.execute(select(User).limit(1))).scalars().first()
    db.add(AdventureTemplate(id="tpl-held", title="H", owner_id=user.id))
    for scene_id in ("CELL", "CELLAR"):
        db.add(WorldScene(id=scene_id, template_id="tpl-held", label=scene_id, description="Cold"))

    def add(entity_id: str, scene: str, **fields) -> None:
        values = {"entity_type": "OBJECT", "item_type": "PICKABLE", "description": "x", **fields}
        db.add(
            WorldEntity(
                id=entity_id,
                template_id="tpl-held",
                name=entity_id,
                current_scene_id=scene,
                **values,
            )
        )

    add("COINS", "CELL", metadata_json={"stack": {"quantity": 5, "max": 99, "places": []}})
    add("RUBY", "CELL", metadata_json={"stack": {"quantity": 2}})
    add("ROPE", "CELL")
    add("CHEST", "CELL", item_type="CONTAINER", inventory=["RUBY"])
    add("TRADER", "CELLAR", entity_type="NPC", item_type=None)
    await db.commit()


async def _stack(item_id: str) -> dict:
    async with TestSessionLocal() as db:
        return (await _entity(db, "tpl-held", item_id)).metadata_json["stack"]


@pytest.mark.asyncio
async def test_stacks_are_set_on_the_place_that_holds_them(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        await _holder_world(db)
    url = "/api/adventures/tpl-held/editor"

    async def patch(target_type: str, target_id: str, **fields) -> int:
        body = {"target_type": target_type, "target_id": target_id, **fields}
        return (await auth_client.patch(f"{url}/entity", json=body)).status_code

    def held(item_id: str, quantity: int, **extra) -> dict:
        return {"item_id": item_id, "quantity": quantity, **extra}

    # The cell holds the coins themselves, the cellar and the trader more of them
    assert await patch("scene", "CELL", held_stacks=[held("COINS", 8)]) == 200
    assert await patch("scene", "CELLAR", held_stacks=[held("COINS", 7, hidden=True)]) == 200
    assert await patch("npc", "TRADER", held_stacks=[held("COINS", 3)]) == 200
    assert await patch("object", "CHEST", held_stacks=[held("RUBY", 4), held("COINS", 20)]) == 200
    coins = await _stack("COINS")
    assert coins["quantity"] == 8
    assert coins["places"] == [
        {"at": "CELLAR", "quantity": 7, "hidden": True},
        {"at": "TRADER", "quantity": 3, "hidden": False},
        {"at": "CHEST", "quantity": 20, "hidden": False},
    ]
    assert await _stack("RUBY") == {"quantity": 4, "max": 0, "places": []}

    # Only items with a quantity; the item form leaves the places alone
    assert await patch("npc", "TRADER", held_stacks=[held("ROPE", 2)]) == 400
    assert await patch("object", "COINS", stack={"quantity": 6, "max": 50}) == 200
    assert (await _stack("COINS"))["places"] == coins["places"]

    # Renamed holders are followed, removed and deleted ones are forgotten
    assert await patch("scene", "CELLAR", new_id="VAULT") == 200
    assert await patch("npc", "TRADER", new_id="BARON") == 200
    places = [place["at"] for place in (await _stack("COINS"))["places"]]
    assert places == ["VAULT", "BARON", "CHEST"]
    assert await patch("object", "CHEST", held_stacks=[]) == 200
    assert (await auth_client.delete(f"{url}/scene/VAULT")).status_code == 200
    assert (await _stack("COINS")) == {"quantity": 6, "max": 50, "places": []}
    assert (await _stack("RUBY"))["quantity"] == 4
