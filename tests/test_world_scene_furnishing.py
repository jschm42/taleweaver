"""Furnish a scene: decorations and usable objects from the small model."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.editing import scene_furnish_routes
from backend.engine.world.scene_furnishing import (
    SceneFurnishing,
    UsableObject,
    build_furnish_prompt,
    clean_furnishing,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


def _object(name, **overrides):
    values = {"description": "Old oak.", "item_type": "CONTAINER", "is_portable": False}
    return UsableObject(name=name, appearance="oak", **{**values, **overrides})


def _scene(*decorations):
    return SimpleNamespace(
        label="Bedroom", description="A cold room.", decorative_objects=list(decorations)
    )


def test_clean_drops_repeats_and_keeps_the_limits():
    # Arrange
    raw = SceneFurnishing(
        decorations=["Rug.", " ", "Wardrobe", "window", *[f"item {i}" for i in range(9)]],
        objects=[_object("Wardrobe"), _object("Bed"), _object("A"), _object("B"), _object("C")],
    )

    # Act
    result = clean_furnishing(raw, _scene("rug", "mirror"), ["Bed"], include_objects=True)

    # Assert: 2 of 7 places are taken; the wardrobe stays the usable object.
    assert result.decorations == ["window", "item 0", "item 1", "item 2", "item 3"]
    assert [o.name for o in result.objects] == ["Wardrobe", "A", "B"]


def test_clean_drops_objects_nobody_asked_for():
    raw = SceneFurnishing(decorations=["rug"], objects=[_object("Wardrobe")])
    result = clean_furnishing(raw, _scene(), [], include_objects=False)
    assert result.decorations == ["rug"] and result.objects == []


def test_prompt_prefers_the_premise_and_lists_what_is_there():
    # Arrange
    adventure = SimpleNamespace(title="Manor", premise="A haunted manor.", plot="SECRET", teaser="")
    section = {"label": "East Wing", "description": "Dusty halls."}

    # Act
    prompt = build_furnish_prompt(adventure, _scene("rug"), section, ["Bed"], include_objects=True)

    # Assert
    assert "A haunted manor." in prompt and "SECRET" not in prompt
    assert "REGION: East Wing\nDusty halls." in prompt
    assert "- rug\n- Bed" in prompt
    assert "exactly 6 new decorations and 1 to 3 objects" in prompt


class _FakeLLM:
    calls: list[dict] = []

    def __init__(self, **_kwargs):
        pass

    async def aexecute_complex_task(self, **kwargs):
        _FakeLLM.calls.append(kwargs)
        return SceneFurnishing(decorations=["rug", "candle"], objects=[_object("Wardrobe")])


@pytest.mark.asyncio
async def test_endpoint_suggests_without_storing(auth_client, setup_test_db, monkeypatch):
    # Arrange
    monkeypatch.setattr(scene_furnish_routes, "GameMasterLLM", _FakeLLM)
    _FakeLLM.calls.clear()
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "test_user"))).scalar_one()
        db.add(AdventureTemplate(id="manor", title="Manor", owner_id=owner.id))
        db.add(AdventureTemplate(id="foreign", title="Foreign", owner_id="someone-else"))
        for scene_id, decorations in (("BEDROOM", ["rug"]), ("FULL", list("abcdefg"))):
            db.add(
                WorldScene(
                    id=scene_id,
                    template_id="manor",
                    label=scene_id,
                    description="d",
                    decorative_objects=decorations,
                )
            )
        await db.commit()
    url = "/api/adventures/manor/editor/scenes/{}/furnish"

    # Act
    both = await auth_client.post(url.format("BEDROOM"), json={"include_objects": True})
    full = await auth_client.post(url.format("FULL"), json={})
    missing = await auth_client.post(url.format("NOPE"), json={})
    foreign = await auth_client.post("/api/adventures/foreign/editor/scenes/X/furnish", json={})

    # Assert
    assert both.status_code == 200, both.text
    assert both.json()["decorations"] == ["candle"]
    assert [o["name"] for o in both.json()["objects"]] == ["Wardrobe"]
    assert full.json() == {"decorations": [], "objects": []}
    assert len(_FakeLLM.calls) == 1
    assert missing.status_code == 404 and foreign.status_code in (403, 404)
    async with TestSessionLocal() as db:
        scene = (
            await db.execute(select(WorldScene).where(WorldScene.id == "BEDROOM"))
        ).scalar_one()
        assert scene.decorative_objects == ["rug"]
        assert (await db.execute(select(WorldEntity))).scalars().all() == []
