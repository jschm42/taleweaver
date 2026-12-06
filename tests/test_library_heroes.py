"""Library characters as heroes: stat rules, talent filter, selection, session start, redraw.

Spec: docs/specs/selectable_protagonists.md, sections 5.3-5.5.
"""

import pytest
import uuid6
from sqlalchemy import select

from backend.api.routes.adventures import portrait_redraw
from backend.core.auth import create_access_token
from backend.engine.characters.library_heroes import talent_works_here
from backend.engine.characters.presets import normalize_selection
from backend.engine.characters.stat_rules import clamp_sheet, normalize_stat_rules
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal

RULES = {"attributes": {"min": 3, "max": 18}, "attribute_budget": 72, "hp": [60, 120]}
STRONG = {
    "name": "Mira Vex",
    "role": "Rogue",
    "tags": ["rogue"],
    "hp": 300,
    "stamina": 80,
    "mana": 20,
    "strength": 30,
    "dexterity": 16,
    "intelligence": 12,
    "wisdom": 10,
    "charisma": 14,
    "armor_class": 12,
    "talents": [
        {"id": "SNEAK", "name": "Sneak", "on_use_script": "tw.story.add('quiet')"},
        {"id": "OLD", "name": "Old Key", "on_use_script": "tw.objects.get('OLD_KEY')"},
        {"id": "BAD", "name": "Broken", "on_use_script": "if"},
    ],
}


def _sheet(**values) -> dict:
    base = {key: 10 for key in ("strength", "dexterity", "intelligence", "wisdom", "charisma")}
    return {**base, "armor_class": 10, "hp": 100, "stamina": 100, "mana": 100, **values}


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


# --- stat rules -------------------------------------------------------------------------------


def test_stat_rules_are_normalized_and_empty_rules_are_none():
    # Arrange / Act
    rules = normalize_stat_rules({"attributes": [20, 5], "hp": {"min": 50}, "mana": "x"})

    # Assert
    assert rules == {"attributes": {"min": 5, "max": 20}, "hp": [50, 9999]}
    assert normalize_stat_rules({}) is None
    assert normalize_stat_rules(None) is None


def test_clamp_sheet_clamps_attributes_budget_and_vitals():
    # Arrange
    sheet = _sheet(strength=30, dexterity=18, intelligence=18, wisdom=18, hp=300)

    # Act
    effective, adjusted = clamp_sheet(sheet, normalize_stat_rules(RULES))

    # Assert
    attributes = ("strength", "dexterity", "intelligence", "wisdom", "charisma", "armor_class")
    assert sum(effective[key] for key in attributes) <= 72
    assert all(3 <= effective[key] <= 18 for key in attributes)
    assert effective["hp"] == 120
    assert adjusted["strength"] == 30
    assert adjusted["hp"] == 300
    assert sheet["strength"] == 30


def test_clamp_sheet_without_rules_changes_nothing():
    # Arrange
    sheet = _sheet(strength=40)

    # Act
    effective, adjusted = clamp_sheet(sheet, None)

    # Assert
    assert effective == sheet
    assert adjusted == {}


# --- talents ----------------------------------------------------------------------------------


def test_talent_filter_drops_broken_and_foreign_talents():
    # Arrange
    known = {"HALL", "LAMP"}

    # Act
    results = {
        talent["id"]: talent_works_here(talent, known)
        for talent in [
            *STRONG["talents"],
            {"id": "LIGHT", "on_use_script": "tw.objects.get('LAMP')"},
            {"id": "GUARD", "unlock_guard_expression": "tw.player.hp >"},
            {"id": "KEYED", "unlock_required_item_id": "CROWN"},
        ]
    }

    # Assert
    assert results == {
        "SNEAK": True,
        "OLD": False,
        "BAD": False,
        "LIGHT": True,
        "GUARD": False,
        "KEYED": False,
    }


def test_selection_keeps_library_settings():
    # Arrange / Act
    selection = normalize_selection(
        {"allow_library": True, "allow_portrait_redraw": "yes", "stat_rules": RULES}, []
    )

    # Assert
    assert selection["allow_library"] is True
    assert selection["allow_portrait_redraw"] is False
    assert selection["stat_rules"]["attribute_budget"] == 72


# --- API ----------------------------------------------------------------------------------------


async def _seed(allow_library: bool = True, redraw: bool = False) -> tuple[str, str]:
    """An adventure without presets and a player with one strong library character."""
    async with TestSessionLocal() as db:
        owner = User(username="lib_author", hashed_password="x", role="admin")
        player = User(username="lib_player", hashed_password="x", role="user")
        db.add_all([owner, player])
        await db.flush()
        template = AdventureTemplate(
            title="Library",
            owner_id=owner.id,
            version="2.0.0",
            is_ready=True,
            creation_status="Ready",
            original_manifest={"version": "2.0.0", "start_scene_id": "HALL"},
            character_selection={
                "mode": "choose",
                "allow_library": allow_library,
                "allow_portrait_redraw": redraw,
                "stat_rules": RULES,
            },
        )
        db.add(template)
        await db.flush()
        db.add(WorldScene(id="HALL", template_id=template.id, label="Hall", description="A hall."))
        db.add(Avatar(user_id=owner.id, template_id=template.id, name="Bram", role="Knight"))
        character_id = str(uuid6.uuid7())
        db.add(
            UserCharacter(id=character_id, user_id=player.id, sheet={**STRONG, "id": character_id})
        )
        await db.commit()
        return template.id, character_id


@pytest.mark.asyncio
async def test_heroes_endpoint_offers_clamped_library_characters(client):
    # Arrange
    template_id, character_id = await _seed()

    # Act
    resp = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("lib_player"))
    author_view = await client.get(
        f"/api/adventures/{template_id}/heroes", headers=_headers("lib_author")
    )

    # Assert
    body = resp.json()
    card = body["heroes"][1]
    assert body["hero_sources"] == "both"
    assert body["ask"] is True
    assert card["id"] == f"library:{character_id}"
    assert card["source"] == "library"
    assert card["vitals"]["hp"] == 120
    assert card["adjusted"]["hp"] == 300
    assert card["unavailable_talents"] == ["Old Key", "Broken"]
    assert body["portrait_redraw"] is False
    # The author has no library characters, but may still create one at the start.
    assert author_view.json()["ask"] is True
    assert author_view.json()["can_create"] is True


@pytest.mark.asyncio
async def test_heroes_endpoint_hides_library_without_allow_library(client):
    # Arrange
    template_id, _character_id = await _seed(allow_library=False)

    # Act
    resp = await client.get(f"/api/adventures/{template_id}/heroes", headers=_headers("lib_player"))

    # Assert
    assert [h["id"] for h in resp.json()["heroes"]] == ["HERO"]
    assert resp.json()["mode"] == "fixed"


async def _session_avatar(game_id: str) -> tuple[Avatar, SessionState]:
    async with TestSessionLocal() as db:
        session = await db.get(GameSession, game_id)
        state = (
            await db.execute(select(SessionState).where(SessionState.session_id == game_id))
        ).scalar_one()
        return await db.get(Avatar, session.avatar_id), state


@pytest.mark.asyncio
async def test_session_starts_with_the_effective_library_sheet(client, monkeypatch):
    # Arrange
    template_id, character_id = await _seed(redraw=True)
    scheduled: list = []
    monkeypatch.setattr(
        "backend.api.routes.adventures.hero_start.schedule_portrait_redraw",
        lambda *args: scheduled.append(args),
    )
    monkeypatch.setattr(
        "backend.api.routes.adventures.hero_start.can_redraw_portrait", lambda user: True
    )

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": f"library:{character_id}", "redraw_portrait": True},
        headers=_headers("lib_player"),
    )

    # Assert
    assert resp.status_code == 201, resp.text
    avatar, state = await _session_avatar(resp.json()["game_id"])
    assert avatar.name == "Mira Vex"
    assert avatar.max_hp == 120
    assert avatar.strength <= 18
    assert [t["id"] for t in avatar.stats["talents"]] == ["SNEAK"]
    assert avatar.stats["tags"] == ["rogue"]
    assert state.entity_states["__hero__"]["name"] == "Mira Vex"
    assert scheduled == [(resp.json()["game_id"], avatar.user_id)]
    async with TestSessionLocal() as db:
        stored = await db.get(UserCharacter, character_id)
        assert stored.sheet["hp"] == 300


@pytest.mark.asyncio
async def test_library_start_rejects_foreign_or_disallowed_characters(client):
    # Arrange
    template_id, character_id = await _seed()
    closed_id, closed_character = await _seed_closed()

    # Act
    foreign = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": f"library:{character_id}"},
        headers=_headers("lib_author"),
    )
    disallowed = await client.post(
        f"/api/adventures/{closed_id}/sessions/start",
        json={"hero_id": f"library:{closed_character}"},
        headers=_headers("lib_player"),
    )

    # Assert
    assert foreign.status_code == 404
    assert disallowed.status_code == 400


async def _seed_closed() -> tuple[str, str]:
    """A second adventure of the same author that does not allow library heroes."""
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).where(User.username == "lib_author"))).scalar_one()
        player = (await db.execute(select(User).where(User.username == "lib_player"))).scalar_one()
        template = AdventureTemplate(
            title="Closed",
            owner_id=owner.id,
            version="2.0.0",
            is_ready=True,
            creation_status="Ready",
            original_manifest={"version": "2.0.0", "start_scene_id": "HALL"},
            character_presets=[{"id": "MAGE", "name": "Ilva"}],
            character_selection={"mode": "choose"},
        )
        db.add(template)
        await db.flush()
        db.add(WorldScene(id="HALL", template_id=template.id, label="Hall", description="A hall."))
        db.add(Avatar(user_id=owner.id, template_id=template.id, name="Bram", role="Knight"))
        character = (
            await db.execute(select(UserCharacter).where(UserCharacter.user_id == player.id))
        ).scalar_one()
        await db.commit()
        return template.id, character.id


@pytest.mark.asyncio
async def test_redraw_stores_the_new_portrait_on_the_session_only(client, monkeypatch):
    # Arrange
    template_id, character_id = await _seed(redraw=True)
    resp = await client.post(
        f"/api/adventures/{template_id}/sessions/start",
        json={"hero_id": f"library:{character_id}"},
        headers=_headers("lib_player"),
    )
    game_id = resp.json()["game_id"]
    avatar, _state = await _session_avatar(game_id)
    seen: dict = {}

    async def _fake_draw(**kwargs):
        seen.update(kwargs)
        return f"/data/adventures/sessions/{game_id}/visuals/protagonist/new.png"

    monkeypatch.setattr(portrait_redraw.MediaEngine, "generate_entity_image", _fake_draw)

    # Act
    url = await portrait_redraw.redraw_session_portrait(game_id, avatar.user_id)
    wrong_user = await portrait_redraw.redraw_session_portrait(game_id, "someone-else")

    # Assert
    avatar, state = await _session_avatar(game_id)
    assert url and avatar.profile_image == url
    assert state.entity_states["__asset_snapshot__"]["protagonist"] == url
    assert seen["target_dir"].endswith(f"{game_id}/visuals/protagonist")
    assert wrong_user is None


def test_library_settings_survive_the_manifest_round_trip():
    # Arrange
    from backend.engine.characters.transfer import export_hero_section, import_hero_section
    from backend.engine.manifest_apply.roster_apply import incoming_roster

    characters = [{"id": "HERO", "name": "Mara"}]
    selection = {
        "mode": "choose",
        "allow_library": True,
        "allow_portrait_redraw": True,
        "stat_rules": RULES,
        "library_kit": {"inventory": ["LANTERN"]},
        "roster_version": 2,
    }

    # Act
    block = export_hero_section(characters, selection, lambda url: url)
    roster = incoming_roster({"adventure": import_hero_section(block, {})})

    # Assert
    assert roster is not None
    _characters, imported = roster
    assert imported["allow_library"] is True
    assert imported["allow_portrait_redraw"] is True
    assert imported["stat_rules"]["hp"] == [60, 120]
    assert imported["library_kit"]["inventory"] == ["LANTERN"]
