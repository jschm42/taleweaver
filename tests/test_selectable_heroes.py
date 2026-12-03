"""Selectable heroes: presets, the hero choice at session start, kit extras, ``{hero}`` and tw.player.

Spec: docs/specs/selectable_protagonists.md.
"""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.engine.characters.hero_choice import UnknownHeroError, resolve_hero_id
from backend.engine.characters.hero_kit import apply_kit_extras
from backend.engine.characters.hero_text import fill_hero, fill_hero_cutscene
from backend.engine.characters.presets import (
    normalize_kit_extras,
    normalize_presets,
    normalize_selection,
)
from backend.engine.characters.transfer import (
    apply_manifest_hero_section,
    export_hero_section,
    import_hero_section,
)
from backend.engine.scripting.context import GameContext
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal

MAGE = {
    "id": "mage",
    "name": "Ilva",
    "role": "Mage",
    "teaser": "Reads the stars.",
    "tags": ["Mage", "elf", "mage", "bad tag!"],
    "hp": 70,
    "mana": 150,
    "intelligence": 17,
    "talents": [{"id": "FIREBOLT", "name": "Firebolt"}],
}
KIT_EXTRAS = [
    {"tag": "mage", "inventory": ["STAFF"]},
    {"tag": "warrior", "inventory": ["SWORD"]},
]


# --- normalization ----------------------------------------------------------------------------


def test_presets_are_normalized_and_hero_id_is_reserved():
    # Arrange
    raw = [MAGE, {"id": "HERO", "name": "Clash"}, {"id": "MAGE", "name": "Dup"}, {"id": "X"}]

    # Act
    presets = normalize_presets(raw)

    # Assert
    assert [p["id"] for p in presets] == ["MAGE"]
    assert presets[0]["tags"] == ["mage", "elf"]
    assert presets[0]["hp"] == 70
    assert presets[0]["strength"] == 10


def test_selection_falls_back_to_fixed_and_default_hero():
    # Arrange
    presets = normalize_presets([MAGE])

    # Act
    unknown = normalize_selection({"mode": "random", "default_hero_id": "NOBODY"}, presets)
    chosen = normalize_selection({"mode": "choose", "default_hero_id": "mage"}, presets)

    # Assert
    assert unknown["mode"] == "fixed"
    assert unknown["default_hero_id"] == "HERO"
    assert chosen == {**chosen, "mode": "choose", "default_hero_id": "MAGE"}


def test_kit_extras_need_a_tag_and_items():
    # Act
    extras = normalize_kit_extras(
        [
            {"tag": "Mage", "inventory": ["STAFF", "STAFF"], "equipment": {"main_hand": "WAND"}},
            {"tag": "", "inventory": ["X"]},
            {"tag": "rogue"},
        ]
    )

    # Assert
    assert extras == [{"tag": "mage", "inventory": ["STAFF"], "equipment": {"MainHand": "WAND"}}]


def test_resolve_hero_id_respects_mode():
    # Arrange
    fixed = SimpleNamespace(character_presets=[MAGE], character_selection={"mode": "fixed"})
    choose = SimpleNamespace(character_presets=[MAGE], character_selection={"mode": "choose"})

    # Act / Assert
    assert resolve_hero_id(fixed, "MAGE") == "HERO"
    assert resolve_hero_id(choose, "mage") == "MAGE"
    assert resolve_hero_id(choose, None) == "HERO"
    with pytest.raises(UnknownHeroError):
        resolve_hero_id(choose, "GHOST")


# --- kit extras -------------------------------------------------------------------------------


def _item(item_id: str, scene: str = "INVENTORY") -> SimpleNamespace:
    return SimpleNamespace(id=item_id, entity_type="OBJECT", current_scene_id=scene)


def test_kit_extras_grant_matching_items_and_remove_the_rest():
    # Arrange
    avatar = SimpleNamespace(
        stats={"tags": ["mage"]}, inventory=["TORCH"], equipment={"MainHand": None}
    )
    entities = [_item("TORCH"), _item("STAFF", scene="HALL"), _item("SWORD")]
    extras = normalize_kit_extras(KIT_EXTRAS + [{"tag": "mage", "inventory": ["TORCH"]}])

    # Act
    result = apply_kit_extras(avatar, extras, entities)

    # Assert
    assert avatar.inventory == ["TORCH", "STAFF"]
    assert result.granted == {"STAFF"}
    assert result.entity_overrides["STAFF"]["current_scene_id"] == "INVENTORY"
    assert result.entity_overrides["SWORD"]["current_scene_id"] == "__DESTROYED__"
    assert "TORCH" not in result.entity_overrides


# --- placeholders and tw.player ---------------------------------------------------------------


def test_fill_hero_replaces_only_hero_placeholders():
    # Arrange
    avatar = SimpleNamespace(name="Ilva", role="Mage")

    # Act
    text = fill_hero("{hero} the {hero_role} meets {villain}.", avatar)
    cutscene = fill_hero_cutscene(
        {"title": "{hero}", "slides": [{"passages": ["Hi {hero}"]}]},
        {"__hero__": {"name": "Ilva", "role": "Mage"}},
    )

    # Assert
    assert text == "Ilva the Mage meets {villain}."
    assert cutscene["title"] == "Ilva"
    assert cutscene["slides"][0]["passages"] == ["Hi Ilva"]


def test_tw_player_exposes_the_hero_profile():
    # Arrange
    ctx = GameContext(
        avatar_data={
            "name": "Ilva",
            "role": "Mage",
            "character": "Curious",
            "tags": ["mage", "elf"],
            "intelligence": 17,
            "max_hp": 70,
            "talents": [{"id": "FIREBOLT", "name": "Firebolt"}],
        },
        current_scene_id="HALL",
    )

    # Act
    player = ctx.player

    # Assert
    assert player.role == "Mage"
    assert player.personality == "Curious"
    assert player.has_tag("MAGE") and not player.has_tag("warrior")
    assert player.attributes["intelligence"] == 17
    assert player.has_talent("firebolt")
    assert player.max_hp == 70


# --- manifest transfer ------------------------------------------------------------------------


def test_export_import_round_trip_keeps_presets_and_portraits():
    # Arrange
    source = SimpleNamespace(
        character_presets=[{**MAGE, "profile_image": "/data/adventures/library/a/mage.png"}],
        character_selection={"mode": "choose", "known_tags": ["mage"]},
        starting_kit_extras=KIT_EXTRAS,
    )
    block = export_hero_section(source, lambda url: "assets/mage.png")
    target = SimpleNamespace()

    # Act
    import_hero_section(target, block, {"assets/mage.png": "/data/adventures/library/b/mage.png"})

    # Assert
    assert target.character_presets[0]["profile_image"] == "/data/adventures/library/b/mage.png"
    assert target.character_selection["mode"] == "choose"
    assert target.character_selection["known_tags"] == ["mage"]
    assert len(target.starting_kit_extras) == 2


def test_manifest_apply_keeps_stored_portraits_and_untouched_keys():
    # Arrange
    adventure = SimpleNamespace(
        character_presets=[{**MAGE, "profile_image": "/data/x/mage.png"}],
        character_selection={"mode": "choose"},
        starting_kit_extras=KIT_EXTRAS,
    )
    manifest = {"character_presets": [{**MAGE, "name": "Ilva the Wise"}]}

    # Act
    apply_manifest_hero_section(adventure, manifest.get)

    # Assert
    assert adventure.character_presets[0]["name"] == "Ilva the Wise"
    assert adventure.character_presets[0]["profile_image"] == "/data/x/mage.png"
    assert adventure.character_selection["mode"] == "choose"
    assert adventure.starting_kit_extras == KIT_EXTRAS


# --- session start (API) ----------------------------------------------------------------------


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _seed_adventure(mode: str = "choose") -> str:
    async with TestSessionLocal() as db:
        user = User(username="heroes", hashed_password="x", role="admin")
        db.add(user)
        await db.flush()
        template = AdventureTemplate(
            title="Heroes",
            owner_id=user.id,
            version="2.0.0",
            is_ready=True,
            creation_status="Ready",
            original_manifest={"version": "2.0.0", "start_scene_id": "HALL"},
            plot="{hero} must find the {hero_role}'s lost book.",
            intro_text="Welcome, {hero}.",
            character_presets=[MAGE],
            character_selection={"mode": mode, "default_tags": ["warrior"]},
            starting_kit_extras=KIT_EXTRAS,
        )
        db.add(template)
        await db.flush()
        db.add(WorldScene(id="HALL", template_id=template.id, label="Hall", description="A hall."))
        for item_id in ("STAFF", "SWORD"):
            db.add(
                WorldEntity(
                    id=item_id,
                    template_id=template.id,
                    entity_type="OBJECT",
                    name=item_id.title(),
                    description="A tool.",
                    current_scene_id="INVENTORY",
                    is_in_inventory=True,
                )
            )
        db.add(Avatar(user_id=user.id, template_id=template.id, name="Bram", role="Knight"))
        await db.commit()
        return template.id


async def _session_rows(game_id: str) -> tuple[Avatar, SessionState, dict[str, WorldEntity]]:
    async with TestSessionLocal() as db:
        game_session = await db.get(GameSession, game_id)
        avatar = await db.get(Avatar, game_session.avatar_id)
        state = (
            await db.execute(select(SessionState).where(SessionState.session_id == game_id))
        ).scalar_one()
        rows = (
            await db.execute(select(WorldEntity).where(WorldEntity.session_id == game_id))
        ).scalars()
        return avatar, state, {row.id: row for row in rows}


@pytest.mark.asyncio
async def test_heroes_endpoint_lists_default_hero_and_presets(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure()

    # Act
    resp = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("heroes"))

    # Assert
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "choose"
    assert [h["id"] for h in body["heroes"]] == ["HERO", "MAGE"]
    assert body["heroes"][0]["tags"] == ["warrior"]
    assert "ui_theme" in body and "adventure_tone" in body


@pytest.mark.asyncio
async def test_session_starts_with_chosen_preset_and_its_kit(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure()

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": "MAGE"},
        headers=_headers("heroes"),
    )

    # Assert
    assert resp.status_code == 201, resp.text
    avatar, state, rows = await _session_rows(resp.json()["game_id"])
    assert (avatar.name, avatar.role, avatar.max_mana) == ("Ilva", "Mage", 150)
    assert avatar.stats["tags"] == ["mage", "elf"]
    assert [item["id"] for item in avatar.inventory] == ["STAFF"]
    assert rows["SWORD"].current_scene_id == "__DESTROYED__"
    assert rows["STAFF"].is_in_inventory
    assert state.plot == "Ilva must find the Mage's lost book."
    assert state.entity_states["__hero__"]["id"] == "MAGE"


@pytest.mark.asyncio
async def test_default_hero_gets_the_default_tags_kit(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure()

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/sessions/start", headers=_headers("heroes")
    )

    # Assert
    assert resp.status_code == 201, resp.text
    avatar, _state, rows = await _session_rows(resp.json()["game_id"])
    assert avatar.name == "Bram"
    assert [item["id"] for item in avatar.inventory] == ["SWORD"]
    assert rows["STAFF"].current_scene_id == "__DESTROYED__"


@pytest.mark.asyncio
async def test_unknown_hero_is_rejected_and_fixed_mode_ignores_the_choice(client, setup_test_db):
    # Arrange
    choose_id = await _seed_adventure("choose")

    # Act
    unknown = await client.post(
        f"/api/adventures/{choose_id}/sessions/start",
        json={"hero_id": "GHOST"},
        headers=_headers("heroes"),
    )

    # Assert
    assert unknown.status_code == 400


@pytest.mark.asyncio
async def test_fixed_mode_plays_the_default_hero(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure("fixed")

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": "MAGE"},
        headers=_headers("heroes"),
    )

    # Assert
    assert resp.status_code == 201, resp.text
    avatar, _state, _rows = await _session_rows(resp.json()["game_id"])
    assert avatar.name == "Bram"


@pytest.mark.asyncio
async def test_editor_saves_the_cast_into_the_manifest(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure()

    # Act
    resp = await client.put(
        f"/api/adventures/{template_id}/editor/heroes",
        json={"selection": {"mode": "choose", "known_tags": ["Mage"]}, "kit_extras": []},
        headers=_headers("heroes"),
    )

    # Assert
    assert resp.status_code == 200, resp.text
    async with TestSessionLocal() as db:
        template = await db.get(AdventureTemplate, template_id)
        assert template.character_selection["known_tags"] == ["mage"]
        assert template.starting_kit_extras is None
        assert template.original_manifest["character_presets"][0]["id"] == "MAGE"


def test_validator_flags_missing_kit_items_and_literal_hero_names():
    from backend.core.world_validator import validate_adventure

    payload = {
        "adventure": {
            "plot": "Mira Vex must find the relic.",
            "character_presets": [{"id": "MIRA", "name": "Mira Vex"}],
            "character_selection": {"mode": "choose"},
            "starting_kit_extras": [{"tag": "mage", "inventory": ["WAND", "MISSING_ORB"]}],
        },
        "protagonist": {"name": "Aldric"},
        "objects": [{"id": "WAND", "entity_type": "OBJECT", "item_type": "WEAPON"}],
    }

    codes = {
        (f.code, (f.context or {}).get("item_id") or (f.context or {}).get("hero_name"))
        for f in validate_adventure(payload)
    }

    assert ("kit_extra_item_missing", "MISSING_ORB") in codes
    assert ("kit_extra_item_missing", "WAND") not in codes
    assert ("literal_hero_name", "Mira Vex") in codes
