"""What players may play (``character_selection.hero_sources``): prepared characters, their own
characters, or both (docs/specs/selectable_protagonists.md)."""

from __future__ import annotations

import os
from typing import Any

import pytest
import uuid6
from PIL import Image
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.heroes import check_has_characters, common_starting_items
from backend.engine.blueprint import apply_blueprint, prepare_blueprint
from backend.engine.characters.hero_choice import (
    HeroChoiceRequiredError,
    UnknownHeroError,
    hero_choices,
    resolve_hero_id,
)
from backend.engine.characters.library import portrait_dir
from backend.engine.characters.portrait_drafts import draft_dir
from backend.engine.characters.presets import normalize_presets, normalize_selection
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldScene
from backend.utils.path_security import local_path_to_data_url
from tests.conftest import TestSessionLocal

KNIGHT = {"id": "KNIGHT", "name": "Bram", "starting_inventory": ["SWORD"]}
THIEF = {"id": "THIEF", "name": "Mira", "starting_inventory": ["LOCKPICK"]}
LIBRARY_CARD = {"id": "library:abc", "source": "library", "name": "Own"}


def _selection(**raw: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    characters = normalize_presets([KNIGHT, THIEF])
    return characters, normalize_selection({"roster_version": 2, **raw}, characters)


def _ids(payload: dict[str, Any]) -> list[str]:
    return [hero["id"] for hero in payload["heroes"]]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({}, "adventure"),
        ({"allow_library": True}, "both"),
        ({"allow_library": True, "hero_sources": "library"}, "library"),
        ({"hero_sources": "nonsense"}, "adventure"),
    ],
)
def test_hero_sources_are_normalized(raw: dict, expected: str) -> None:
    # Act
    selection = normalize_selection(raw, [])

    # Assert
    assert selection["hero_sources"] == expected
    assert selection["allow_library"] is (expected != "adventure")


def test_own_characters_only_offers_no_prepared_hero() -> None:
    # Arrange
    characters, selection = _selection(hero_sources="library", mode="choose")

    # Act
    payload = hero_choices(None, characters, selection, [LIBRARY_CARD])
    empty = hero_choices(None, [], selection, [])

    # Assert
    assert _ids(payload) == ["library:abc"]
    assert payload["ask"] is True and payload["can_create"] is True
    assert empty["heroes"] == [] and empty["playable"] is True


def test_fixed_mode_with_both_offers_the_preselected_hero_and_own_ones() -> None:
    # Arrange
    characters, selection = _selection(hero_sources="both", default_hero_id="THIEF")

    # Act
    payload = hero_choices(None, characters, selection, [LIBRARY_CARD])

    # Assert
    assert _ids(payload) == ["THIEF", "library:abc"]
    assert payload["default_hero_id"] == "THIEF"
    assert payload["ask"] is True


def test_prepared_only_in_fixed_mode_does_not_ask() -> None:
    # Arrange
    characters, selection = _selection()

    # Act
    payload = hero_choices(None, characters, selection, [LIBRARY_CARD])

    # Assert
    assert _ids(payload) == ["KNIGHT"]
    assert payload["ask"] is False and payload["can_create"] is False


def test_ghost_is_offered_only_where_prepared_characters_are_missing() -> None:
    # Arrange
    _, both = _selection(hero_sources="both")
    _, library = _selection(hero_sources="library")

    # Act / Assert
    assert _ids(hero_choices(None, [], both, [])) == ["GHOST"]
    assert resolve_hero_id([], both, "GHOST") == "GHOST"
    with pytest.raises(UnknownHeroError):
        resolve_hero_id([], library, "GHOST")


def test_own_characters_only_needs_a_choice() -> None:
    # Arrange
    characters, selection = _selection(hero_sources="library")

    # Act / Assert
    assert resolve_hero_id(characters, selection, "library:abc") == "library:abc"
    with pytest.raises(HeroChoiceRequiredError):
        resolve_hero_id(characters, selection, None)
    with pytest.raises(UnknownHeroError):
        resolve_hero_id(characters, selection, "KNIGHT")


def _context(**selection: Any) -> ValidationContext:
    adventure = {
        "character_presets": [] if selection.pop("empty", False) else [KNIGHT, THIEF],
        "character_selection": {
            "roster_version": 2,
            "library_kit": {"inventory": ["TORCH"]},
            **selection,
        },
    }
    return ValidationContext.from_payload({"adventure": adventure})


def test_validator_follows_the_hero_sources() -> None:
    # Act / Assert
    assert check_has_characters(_context(empty=True, hero_sources="library")) == []
    assert check_has_characters(_context(empty=True, hero_sources="both"))[0].code == (
        "no_characters"
    )
    assert common_starting_items(_context(hero_sources="library")) == {"TORCH"}
    assert common_starting_items(_context(hero_sources="adventure")) == set()


def test_blueprint_key_sets_the_hero_sources() -> None:
    # Arrange
    prepared = prepare_blueprint("A test.\n\n[World]\nhero_sources: own\n\n[Scene: HALL] Hall\n")
    assert prepared is not None
    manifest: dict[str, Any] = {"scenes": [{"id": "HALL", "name": "Hall", "description": "."}]}

    # Act
    violations = apply_blueprint(manifest, prepared.blueprint)

    # Assert
    assert not violations
    selection = manifest.get("character_selection") or manifest["adventure"]["character_selection"]
    assert selection["hero_sources"] == "library"


# --- endpoints ----------------------------------------------------------------------------------


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _seed(sources: str) -> tuple[str, str]:
    """A ready roster adventure with the given ``hero_sources`` and a player with one character."""
    async with TestSessionLocal() as db:
        owner = User(username="src_author", hashed_password="x", role="admin")
        player = User(username="src_player", hashed_password="x", role="user")
        db.add_all([owner, player])
        await db.flush()
        template = AdventureTemplate(
            title="Sources",
            teaser="A quiet harbour town.",
            plot="SECRET PLOT",
            owner_id=owner.id,
            version="2.0.0",
            is_ready=True,
            creation_status="Ready",
            original_manifest={"version": "2.0.0", "start_scene_id": "HALL"},
            character_presets=[{"id": "KNIGHT", "name": "Bram"}],
            character_selection={"roster_version": 2, "hero_sources": sources},
        )
        db.add(template)
        await db.flush()
        db.add(WorldScene(id="HALL", template_id=template.id, label="Hall", description="A hall."))
        character_id = str(uuid6.uuid7())
        db.add(
            UserCharacter(
                id=character_id, user_id=player.id, sheet={"id": character_id, "name": "Own"}
            )
        )
        await db.commit()
        return template.id, character_id


@pytest.mark.asyncio
async def test_start_without_hero_is_refused_for_own_characters_only(client) -> None:
    # Arrange
    template_id, character_id = await _seed("library")
    url = f"/api/adventures/{template_id}/sessions/start"

    # Act
    missing = await client.post(url, json={}, headers=_headers("src_player"))
    prepared = await client.post(url, json={"hero_id": "KNIGHT"}, headers=_headers("src_player"))
    own = await client.post(
        url, json={"hero_id": f"library:{character_id}"}, headers=_headers("src_player")
    )

    # Assert
    assert missing.status_code == 409
    assert prepared.status_code == 400
    assert own.status_code == 201, own.text


@pytest.mark.asyncio
async def test_new_hero_generation_uses_only_public_adventure_facts(client, monkeypatch) -> None:
    # Arrange
    template_id, _ = await _seed("both")
    closed_id, _ = await _seed_closed()
    seen: list = []

    async def fake_generate(user, payload, context):
        seen.append(context)
        return {"name": "New"}

    monkeypatch.setattr("backend.api.routes.adventures.hero_routes.generate_sheet", fake_generate)

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/heroes/generate",
        json={"prompt": "a sailor"},
        headers=_headers("src_player"),
    )
    refused = await client.post(
        f"/api/adventures/{closed_id}/heroes/generate",
        json={"prompt": "a sailor"},
        headers=_headers("src_player"),
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert "harbour" in seen[0].setting
    assert "SECRET" not in seen[0].setting
    assert seen[0].item_catalog is None and seen[0].allow_combat is False
    assert refused.status_code == 403


async def _seed_closed() -> tuple[str, None]:
    """A ready adventure of the same author that offers prepared characters only."""
    async with TestSessionLocal() as db:
        template = AdventureTemplate(
            title="Closed",
            owner_id=(await _user_id(db, "src_author")),
            version="2.0.0",
            is_ready=True,
            creation_status="Ready",
            character_presets=[{"id": "KNIGHT", "name": "Bram"}],
            character_selection={"roster_version": 2},
        )
        db.add(template)
        await db.commit()
        return template.id, None


async def _user_id(db, username: str) -> str:
    result = await db.execute(select(User.id).where(User.username == username))
    return result.scalar_one()


@pytest.fixture
def data_dir(monkeypatch, tmp_path):
    """Portraits go to a temporary DATA_DIR, never into the project's data folder."""
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path


def _write_draft(user_id: str, name: str = "draft.png") -> str:
    """A real image in the user's drafts folder; returns its /data/ URL."""
    path = os.path.join(draft_dir(user_id), name)
    Image.new("RGB", (4, 4), "red").save(path)
    return local_path_to_data_url(path)


@pytest.mark.asyncio
async def test_portrait_draft_is_drawn_from_the_unsaved_sheet(
    client, monkeypatch, data_dir
) -> None:
    # Arrange
    template_id, _ = await _seed("both")
    async with TestSessionLocal() as db:
        player_id = await _user_id(db, "src_player")
    old_draft = _write_draft(player_id, "old.png")
    calls: list = []

    async def fake_draw(sheet, user, *, entity_id, target_dir, style_instruction, **kwargs):
        calls.append((sheet["name"], target_dir, style_instruction, kwargs["use_advanced_model"]))
        return _write_draft(player_id, "new.png")

    module = "backend.api.routes.adventures.new_hero_portrait"
    monkeypatch.setattr(f"{module}.draw_portrait", fake_draw)
    monkeypatch.setattr(f"{module}.can_redraw_portrait", lambda user: True)
    monkeypatch.setattr(f"{module}._style_instruction", lambda *args, **kwargs: "ink wash")
    body = {"sheet": {"name": "Ira"}, "quality": "high", "replace": old_draft}

    # Act
    resp = await client.post(
        f"/api/adventures/{template_id}/heroes/portrait", json=body, headers=_headers("src_player")
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert resp.json()["profile_image"].endswith("/drafts/new.png")
    assert calls == [("Ira", draft_dir(player_id), "ink wash", True)]
    assert not os.path.exists(os.path.join(draft_dir(player_id), "old.png"))


@pytest.mark.asyncio
async def test_kept_draft_moves_onto_the_library_character(client, data_dir) -> None:
    # Arrange
    template_id, character_id = await _seed("both")
    async with TestSessionLocal() as db:
        player_id = await _user_id(db, "src_player")
    draft = _write_draft(player_id, "keep.png")
    _write_draft(player_id, "keep_thumb.png")
    url = f"/api/adventures/{template_id}/heroes/portrait/keep"

    # Act
    foreign = await client.post(
        url,
        json={"character_id": character_id, "profile_image": draft},
        headers=_headers("src_author"),
    )
    kept = await client.post(
        url,
        json={"character_id": character_id, "profile_image": draft},
        headers=_headers("src_player"),
    )
    again = await client.post(
        url,
        json={"character_id": character_id, "profile_image": draft},
        headers=_headers("src_player"),
    )

    # Assert
    assert foreign.status_code == 404
    assert kept.status_code == 200, kept.text
    async with TestSessionLocal() as db:
        stored = (await db.get(UserCharacter, character_id)).sheet["profile_image"]
    assert "/drafts/" not in stored and stored.startswith(f"/data/characters/{player_id}/")
    assert os.listdir(draft_dir(player_id)) == []
    assert os.path.isfile(
        os.path.join(
            portrait_dir(player_id), stored.rsplit("/", 1)[1].replace(".png", "_thumb.png")
        )
    )
    assert again.status_code == 404


@pytest.mark.asyncio
async def test_discard_only_deletes_the_users_own_drafts(client, data_dir) -> None:
    # Arrange
    template_id, character_id = await _seed("both")
    async with TestSessionLocal() as db:
        player_id = await _user_id(db, "src_player")
    draft = _write_draft(player_id, "gone.png")
    _write_draft(player_id, "gone_thumb.png")
    portrait = local_path_to_data_url(os.path.join(portrait_dir(player_id), "kept.png"))
    Image.new("RGB", (4, 4)).save(os.path.join(portrait_dir(player_id), "kept.png"))
    url = f"/api/adventures/{template_id}/heroes/portrait/discard"

    # Act
    other = await client.post(url, json={"profile_image": draft}, headers=_headers("src_author"))
    still_there = os.path.exists(os.path.join(draft_dir(player_id), "gone.png"))
    own = await client.post(url, json={"profile_image": draft}, headers=_headers("src_player"))
    library = await client.post(
        url, json={"profile_image": portrait}, headers=_headers("src_player")
    )

    # Assert
    assert other.status_code == own.status_code == library.status_code == 204
    assert still_there
    assert os.listdir(draft_dir(player_id)) == []
    assert os.path.exists(os.path.join(portrait_dir(player_id), "kept.png"))


@pytest.mark.asyncio
async def test_portrait_draft_needs_own_characters_and_image_generation(
    client, monkeypatch
) -> None:
    # Arrange
    template_id, _ = await _seed("both")
    closed_id, _ = await _seed_closed()
    module = "backend.api.routes.adventures.new_hero_portrait"
    body = {"sheet": {"name": "Ira"}}

    # Act
    no_images = await client.post(
        f"/api/adventures/{template_id}/heroes/portrait", json=body, headers=_headers("src_player")
    )
    monkeypatch.setattr(f"{module}.can_redraw_portrait", lambda user: True)
    closed = await client.post(
        f"/api/adventures/{closed_id}/heroes/portrait", json=body, headers=_headers("src_player")
    )

    # Assert
    assert no_images.status_code == 400
    assert closed.status_code == 403
