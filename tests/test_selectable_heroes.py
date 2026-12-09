"""Characters: the roster, the hero choice at session start, the Ghost, ``{hero}`` and tw.player.

Spec: docs/specs/selectable_protagonists.md.
"""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.engine.characters.hero_choice import (
    NoCharactersError,
    UnknownHeroError,
    resolve_hero_id,
)
from backend.engine.characters.hero_kit import kit_overrides, roster_item_ids
from backend.engine.characters.hero_text import (
    fill_hero,
    fill_hero_cutscene,
    hero_state,
    hero_teaser,
)
from backend.engine.characters.legacy_roster import upgrade_legacy_roster
from backend.engine.characters.presets import hero_data, normalize_presets, normalize_selection
from backend.engine.characters.transfer import export_hero_section, import_hero_section
from backend.engine.manifest_apply.roster_apply import incoming_roster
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
KNIGHT = {
    "id": "HERO",
    "name": "Bram",
    "role": "Knight",
    "tags": ["warrior"],
    "starting_inventory": ["SWORD"],
}
KIT_EXTRAS = [
    {"tag": "mage", "inventory": ["STAFF"]},
    {"tag": "warrior", "inventory": ["SWORD"]},
]


# --- normalization ----------------------------------------------------------------------------


def test_characters_are_normalized_and_ghost_is_reserved():
    # Arrange
    raw = [MAGE, {"id": "GHOST", "name": "Boo"}, {"id": "MAGE", "name": "Dup"}, {"id": "X"}]

    # Act
    characters = normalize_presets(raw)

    # Assert
    assert [c["id"] for c in characters] == ["MAGE"]
    assert characters[0]["tags"] == ["mage", "elf"]
    assert characters[0]["hp"] == 70
    assert characters[0]["strength"] == 10
    assert characters[0]["starting_inventory"] == []


def test_selection_falls_back_to_fixed_and_the_first_character():
    # Arrange
    characters = normalize_presets([MAGE, KNIGHT])

    # Act
    unknown = normalize_selection({"mode": "random", "default_hero_id": "NOBODY"}, characters)
    chosen = normalize_selection({"mode": "choose", "default_hero_id": "hero"}, characters)

    # Assert
    assert unknown["mode"] == "fixed"
    assert unknown["default_hero_id"] == "MAGE"
    assert (chosen["mode"], chosen["default_hero_id"]) == ("choose", "HERO")


def test_resolve_hero_id_respects_mode_and_the_ghost():
    # Arrange
    characters = normalize_presets([KNIGHT, MAGE])
    fixed = normalize_selection({"mode": "fixed"}, characters)
    choose = normalize_selection({"mode": "choose"}, characters)

    # Act / Assert
    assert resolve_hero_id(characters, fixed, "MAGE") == "HERO"
    assert resolve_hero_id(characters, choose, "mage") == "MAGE"
    assert resolve_hero_id(characters, choose, None) == "HERO"
    with pytest.raises(UnknownHeroError):
        resolve_hero_id(characters, choose, "GHOST")
    with pytest.raises(NoCharactersError):
        resolve_hero_id([], normalize_selection({}, []), None)
    assert resolve_hero_id([], normalize_selection({}, []), "ghost") == "GHOST"


# --- the old hero model -----------------------------------------------------------------------


def test_legacy_protagonist_presets_and_kit_extras_become_characters():
    # Arrange
    protagonist = {"name": "Bram", "role": "Knight", "starting_inventory": ["TORCH"]}
    selection = {"mode": "choose", "default_tags": ["warrior"], "default_teaser": "Brave."}

    # Act
    characters, result = upgrade_legacy_roster(protagonist, [MAGE], selection, KIT_EXTRAS)

    # Assert
    hero, mage = characters
    assert (hero["id"], hero["tags"], hero["teaser"]) == ("HERO", ["warrior"], "Brave.")
    assert hero["starting_inventory"] == ["TORCH", "SWORD"]
    assert mage["starting_inventory"] == ["TORCH", "STAFF"]
    assert result["roster_version"] == 2
    assert "default_tags" not in result


# --- starting items ---------------------------------------------------------------------------


def _item(item_id: str, scene: str = "INVENTORY") -> SimpleNamespace:
    return SimpleNamespace(id=item_id, entity_type="OBJECT", current_scene_id=scene)


def test_kit_overrides_move_the_chosen_items_and_remove_the_rest():
    # Arrange
    characters = normalize_presets([KNIGHT, {**MAGE, "starting_inventory": ["TORCH", "STAFF"]}])
    selection = normalize_selection({"library_kit": {"inventory": ["MAP"]}}, characters)
    entities = [_item("TORCH"), _item("STAFF", scene="HALL"), _item("SWORD"), _item("MAP")]

    # Act
    overrides = kit_overrides({"TORCH", "STAFF"}, roster_item_ids(characters, selection), entities)

    # Assert
    assert overrides["STAFF"]["current_scene_id"] == "INVENTORY"
    assert overrides["SWORD"]["current_scene_id"] == "__DESTROYED__"
    assert overrides["MAP"]["current_scene_id"] == "__DESTROYED__"
    assert "TORCH" not in overrides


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


def test_hero_state_keeps_the_filled_teaser_for_the_hover_card():
    # Arrange
    avatar = SimpleNamespace(name="Ilva", role="Mage")

    # Act
    with_teaser = hero_state("MAGE", avatar, "  {hero} reads the stars. ")
    without = hero_state("MAGE", avatar)

    # Assert
    assert hero_teaser({"__hero__": with_teaser}) == "Ilva reads the stars."
    assert "teaser" not in without
    assert hero_teaser({"__hero__": without}) == ""
    assert hero_teaser({}) == ""
    assert hero_teaser(None) == ""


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


def test_export_import_round_trip_keeps_characters_and_portraits():
    # Arrange
    characters = normalize_presets(
        [KNIGHT, {**MAGE, "profile_image": "/data/adventures/library/a/mage.png"}]
    )
    selection = normalize_selection({"mode": "choose", "known_tags": ["mage"]}, characters)
    block = export_hero_section(characters, {**selection, "roster_version": 2}, lambda u: "m.png")

    # Act
    section = import_hero_section(block, {"m.png": "/data/adventures/library/b/mage.png"})
    imported, imported_selection = incoming_roster({"adventure": section})

    # Assert
    assert [c["id"] for c in imported] == ["HERO", "MAGE"]
    assert imported[0]["starting_inventory"] == ["SWORD"]
    assert imported[1]["profile_image"] == "/data/adventures/library/b/mage.png"
    assert imported_selection["mode"] == "choose"
    assert imported_selection["known_tags"] == ["mage"]


def test_a_manifest_without_characters_keeps_the_stored_ones():
    # Act
    roster = incoming_roster({"scenes": []})

    # Assert
    assert roster is None


# --- session start (API) ----------------------------------------------------------------------


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _seed_adventure(
    mode: str = "choose", roster: bool = False, characters: list | None = None
) -> str:
    """An old-model adventure (avatar row, presets, kit extras) or a roster adventure."""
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
        )
        if roster:
            template.character_presets = (
                characters
                if characters is not None
                else [KNIGHT, {**MAGE, "starting_inventory": ["STAFF"]}]
            )
            template.character_selection = {"mode": mode, "roster_version": 2}
        else:
            template.character_presets = [MAGE]
            template.character_selection = {"mode": mode, "default_tags": ["warrior"]}
            template.starting_kit_extras = KIT_EXTRAS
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
        if not roster:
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
@pytest.mark.parametrize("roster", [False, True])
async def test_heroes_endpoint_lists_the_characters(client, setup_test_db, roster):
    # Arrange
    template_id = await _seed_adventure(roster=roster)

    # Act
    resp = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("heroes"))

    # Assert
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "choose"
    assert body["playable"] is True
    assert [h["id"] for h in body["heroes"]] == ["HERO", "MAGE"]
    assert body["heroes"][0]["tags"] == ["warrior"]
    assert "ui_theme" in body and "adventure_tone" in body


@pytest.mark.asyncio
@pytest.mark.parametrize("roster", [False, True])
async def test_session_starts_with_the_chosen_character_and_its_kit(client, setup_test_db, roster):
    # Arrange
    template_id = await _seed_adventure(roster=roster)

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
    assert state.entity_states["__hero__"]["teaser"] == "Reads the stars."


@pytest.mark.asyncio
async def test_old_protagonist_plays_with_its_tag_kit(client, setup_test_db):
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
async def test_unknown_hero_and_the_ghost_are_rejected_while_characters_exist(
    client, setup_test_db
):
    # Arrange
    choose_id = await _seed_adventure("choose", roster=True)

    # Act
    unknown = await client.post(
        f"/api/adventures/{choose_id}/sessions/start",
        json={"hero_id": "NOBODY"},
        headers=_headers("heroes"),
    )
    ghost = await client.post(
        f"/api/adventures/{choose_id}/sessions/start",
        json={"hero_id": "GHOST"},
        headers=_headers("heroes"),
    )

    # Assert
    assert unknown.status_code == 400
    assert ghost.status_code == 400


@pytest.mark.asyncio
async def test_fixed_mode_plays_the_preselected_character(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure("fixed", roster=True)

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
async def test_without_characters_the_start_fails_unless_the_ghost_plays(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure(roster=True, characters=[])

    # Act
    heroes = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("heroes"))
    refused = await client.post(
        f"/api/adventures/{template_id}/sessions/start", headers=_headers("heroes")
    )
    ghost = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": "GHOST"},
        headers=_headers("heroes"),
    )

    # Assert
    assert heroes.json()["playable"] is False
    assert heroes.json()["no_characters_message"]
    assert [(h["id"], h["source"]) for h in heroes.json()["heroes"]] == [("GHOST", "ghost")]
    assert heroes.json()["default_hero_id"] == "GHOST"
    assert refused.status_code == 409
    assert "no playable character" in refused.json()["detail"]
    assert ghost.status_code == 201, ghost.text
    avatar, state, rows = await _session_rows(ghost.json()["game_id"])
    assert (avatar.name, avatar.max_hp, avatar.max_mana, avatar.strength) == ("Ghost", 100, 0, 10)
    assert avatar.inventory == []
    assert state.entity_states["__hero__"]["id"] == "GHOST"
    assert rows["STAFF"].current_scene_id == "INVENTORY"


@pytest.mark.asyncio
async def test_editor_stores_an_old_adventure_as_its_characters(client, setup_test_db):
    # Arrange
    template_id = await _seed_adventure()

    # Act
    resp = await client.put(
        f"/api/adventures/{template_id}/editor/heroes",
        json={"selection": {"mode": "choose", "known_tags": ["Mage"]}},
        headers=_headers("heroes"),
    )

    # Assert
    assert resp.status_code == 200, resp.text
    async with TestSessionLocal() as db:
        template = await db.get(AdventureTemplate, template_id)
        characters, selection = hero_data(template)
        assert [c["id"] for c in characters] == ["HERO", "MAGE"]
        assert selection["known_tags"] == ["mage"]
        assert template.starting_kit_extras is None
        manifest = template.original_manifest
        assert [c["id"] for c in manifest["character_presets"]] == ["HERO", "MAGE"]
        assert manifest["protagonist"]["name"] == "Bram"


def test_validator_checks_characters_and_literal_hero_names():
    from backend.core.world_validator import validate_adventure

    payload = {
        "adventure": {
            "plot": "Mira Vex must find the relic.",
            "character_presets": [
                {"id": "MIRA", "name": "Mira Vex", "starting_inventory": ["WAND", "MISSING_ORB"]},
                {"id": "ALDRIC", "name": "Aldric"},
            ],
            "character_selection": {"mode": "choose", "roster_version": 2},
        },
        "objects": [{"id": "WAND", "entity_type": "OBJECT", "item_type": "WEAPON"}],
    }
    empty = {"adventure": {"character_selection": {"roster_version": 2}}}

    codes = {
        (f.code, (f.context or {}).get("missing_ref") or (f.context or {}).get("hero_name"))
        for f in validate_adventure(payload)
    }
    empty_codes = {f.code for f in validate_adventure(empty)}

    assert ("character_item_missing", "MISSING_ORB") in codes
    assert ("character_item_missing", "WAND") not in codes
    assert ("literal_hero_name", "Mira Vex") in codes
    assert "no_characters" in empty_codes
