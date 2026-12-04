"""Characters in world generation: blueprint blocks, schema and manifest apply."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.engine.blueprint import analyze_blueprint, apply_blueprint, prepare_blueprint
from backend.engine.blueprint.prompt import blueprint_payload
from backend.engine.blueprint.region_mode import RegionWorld, analyze_region_blueprint
from backend.engine.characters.presets import hero_data
from backend.engine.world.world_hero_schema import HeroPresetSchema
from backend.engine.world.world_manifest_applier import apply_manifest
from backend.engine.world.world_schemas import WorldManifesto
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.user import User
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal

BLUEPRINT = """A heist in a drowned city.

[World]
hero_tags: thief, scholar
library_heroes: yes
hero_attributes: 3-18
hero_budget: 70
hero_hp: 60-120

[Protagonist] Mara Voss
role: Smuggler
tags: smuggler
teaser: Knows every canal.

[Protagonist] Quill (THIEF)
role: Cat burglar
tags: thief
dex: 16
hp: 80
inventory: LANTERN, LOCKPICK
weapon: KNIFE
on_hp_change: tw.send('A close call.')
  [Talent: SHADOW_STEP] Shadow Step
  Slip past a guard unseen.

[Hero: SCHOLAR] Ines
role: Archivist
tags: scholar
int: 17
inventory: CIPHER_BOOK, QUILL_PEN

[Kit]
inventory: LANTERN
weapon: KNIFE

[Scene: DOCKS] The Docks
"""


def _generated_manifest() -> dict:
    return {
        "protagonist": {"name": "LLM name", "role": "LLM role", "starting_inventory": []},
        "character_presets": [{"id": "THIEF", "name": "Quill", "role": "Thief", "talents": []}],
        "scenes": [{"id": "DOCKS", "name": "The Docks", "description": "Wet."}],
    }


def test_blueprint_hero_blocks_parse_without_errors():
    # Act
    blueprint, missing = analyze_blueprint(BLUEPRINT)

    # Assert
    assert not blueprint.errors
    assert [b.ref for b in blueprint.of_kind("hero")] == ["THIEF", "SCHOLAR"]
    assert blueprint.first("protagonist").name == "Mara Voss"
    assert blueprint.of_kind("hero")[0].child_blocks("talent")[0].ref == "SHADOW_STEP"
    assert {"LOCKPICK", "CIPHER_BOOK", "QUILL_PEN", "LANTERN", "KNIFE"} <= set(missing)


def test_blueprint_heroes_and_kit_reach_the_manifest():
    # Arrange
    prepared = prepare_blueprint(BLUEPRINT)
    assert prepared is not None
    manifest = _generated_manifest()

    # Act
    payload = blueprint_payload(prepared.blueprint)
    violations = apply_blueprint(manifest, prepared.blueprint)

    # Assert
    assert not violations
    assert [p["id"] for p in payload["character_presets"]] == ["THIEF", "SCHOLAR"]
    assert "kit" in payload
    thief, scholar = manifest["character_presets"]
    assert thief["role"] == "Cat burglar"
    assert thief["dexterity"] == 16
    assert thief["tags"] == ["thief"]
    assert thief["talents"][0]["id"] == "SHADOW_STEP"
    assert thief["starting_inventory"] == ["LANTERN", "LOCKPICK"]
    assert thief["starting_equipment"]["MainHand"] == "KNIFE"
    assert thief["on_hp_change_script"] == "tw.send('A close call.')"
    assert scholar["name"] == "Ines"
    assert scholar["intelligence"] == 17
    assert scholar["starting_inventory"] == ["CIPHER_BOOK", "QUILL_PEN"]
    protagonist = manifest["protagonist"]
    assert protagonist["name"] == "Mara Voss"
    assert protagonist["starting_inventory"] == ["LANTERN"]
    assert protagonist["starting_equipment"]["MainHand"] == "KNIFE"
    assert protagonist["tags"] == ["smuggler"]
    assert protagonist["teaser"] == "Knows every canal."
    selection = manifest["character_selection"]
    assert selection["mode"] == "choose"
    assert selection["known_tags"] == ["thief", "scholar"]
    assert selection["allow_library"] is True
    assert selection["stat_rules"] == {
        "attributes": {"min": 3, "max": 18},
        "attribute_budget": 70,
        "hp": [60, 120],
    }
    assert "starting_kit_extras" not in manifest


def test_explicit_fixed_mode_wins_over_several_protagonists():
    # Arrange
    prepared = prepare_blueprint("[World]\nhero_selection: fixed\n[Protagonist] A\n[Hero: B] Bo\n")
    manifest = {"protagonist": {"name": "A"}}

    # Act
    apply_blueprint(manifest, prepared.blueprint)

    # Assert
    assert manifest["character_selection"]["mode"] == "fixed"
    assert manifest["character_presets"][0]["id"] == "B"


def test_reserved_hero_id_and_the_removed_kit_extra_are_errors():
    # Act
    blueprint, _ = analyze_blueprint("[Protagonist] A\n[Hero: HERO] Bo\n[Kit]\nextra: thief\n")

    # Assert
    messages = [issue.message for issue in blueprint.errors]
    assert any("'HERO' is the default hero" in m for m in messages)
    assert any("every hero has its own starting items" in m for m in messages)


def test_region_mode_ignores_hero_and_kit_blocks():
    # Arrange
    text = "[Hero: B] Bo\n[Kit]\ninventory: X\n[Scene: PASS] Pass\n"

    # Act
    result = analyze_region_blueprint(text, RegionWorld(section_id="NORTH"))

    # Assert
    assert result is not None
    assert "hero" not in result.kinds()
    assert "kit" not in result.kinds()


def test_generation_schema_accepts_heroes_with_their_own_kit():
    # Act
    preset = HeroPresetSchema.model_validate(
        {
            "id": "THIEF",
            "name": "Quill",
            "role": "Thief",
            "description": "Quick.",
            "tags": ["thief"],
            "starting_inventory": ["LOCKPICK"],
            "starting_equipment": {"MainHand": "KNIFE"},
            "on_hp_change_script": "tw.send('Ouch.')",
        }
    )

    # Assert
    assert preset.talents == []
    assert preset.special_actions == []
    assert preset.starting_inventory == ["LOCKPICK"]
    assert preset.starting_equipment is not None
    assert preset.starting_equipment.MainHand == "KNIFE"
    fields = WorldManifesto.model_fields
    assert {"character_presets", "character_selection"} <= set(fields)
    assert "starting_kit_extras" not in fields
    assert fields["character_presets"].default is None


@pytest.mark.asyncio
async def test_manifest_apply_stores_heroes_and_holds_kit_items(
    auth_client, setup_test_db, monkeypatch
):
    # Arrange
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_placeholder",
        AsyncMock(return_value="/data/placeholder.svg"),
    )
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(AdventureTemplate(id="hero-gen-tpl", title="Heist", owner_id=user.id))
        await db.commit()
        manifest = {
            "protagonist": {"name": "Mara", "role": "Smuggler", "starting_inventory": ["LANTERN"]},
            "character_presets": [
                {"id": "thief", "name": "Quill", "role": "Thief", "tags": ["thief"]}
            ],
            "character_selection": {"mode": "choose", "known_tags": ["thief"]},
            "starting_kit_extras": [{"tag": "thief", "inventory": ["LOCKPICK"]}],
            "scenes": [{"id": "DOCKS", "label": "Docks", "description": "Wet."}],
            "objects": [
                {
                    "id": "LANTERN",
                    "name": "Lantern",
                    "description": "Old.",
                    "start_scene_id": "DOCKS",
                },
                {
                    "id": "LOCKPICK",
                    "name": "Lockpick",
                    "description": "Thin.",
                    "start_scene_id": "DOCKS",
                },
            ],
        }

        # Act
        await apply_manifest(db, "hero-gen-tpl", manifest)

    # Assert
    async with TestSessionLocal() as db:
        adventure = await db.get(AdventureTemplate, "hero-gen-tpl")
        characters, selection = hero_data(adventure)
        # The protagonist becomes HERO; the item-free preset gets its kit plus the tag extra.
        assert [c["id"] for c in characters] == ["HERO", "THIEF"]
        assert characters[0]["starting_inventory"] == ["LANTERN"]
        assert characters[1]["starting_inventory"] == ["LANTERN", "LOCKPICK"]
        assert selection["mode"] == "choose"
        assert selection["roster_version"] == 2
        assert adventure.starting_kit_extras is None
        lockpick = (
            (
                await db.execute(
                    select(WorldEntity).where(
                        WorldEntity.template_id == "hero-gen-tpl", WorldEntity.id == "LOCKPICK"
                    )
                )
            )
            .scalars()
            .first()
        )
        assert lockpick.current_scene_id == "INVENTORY"
        avatars = (
            (await db.execute(select(Avatar).where(Avatar.template_id == "hero-gen-tpl")))
            .scalars()
            .all()
        )
        assert avatars == []
