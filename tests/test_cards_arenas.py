"""Talewyrd arenas: design, background image, music, and the arena of a duel."""

from __future__ import annotations

import json
import os
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from PIL import Image

from backend.core.config import settings
from backend.engine.cards import arena_defaults
from backend.engine.cards.arenas import MAX_ARENAS, arena_image_prompt
from backend.engine.cards.art import deck_art_dir
from backend.utils.path_security import data_url_to_local_path, local_path_to_data_url
from tests.test_cards_art import _auth_headers, _configure_server
from tests.test_cards_deck_cover import _image

API = "/api/cards/arenas"


@pytest.fixture(autouse=True)
def _isolate_data(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


async def _upload(client: AsyncClient, headers: dict[str, str]) -> str:
    res = await client.post(
        f"{API}/image/upload", files={"file": ("bg.png", _image((600, 600)))}, headers=headers
    )
    assert res.status_code == 200, res.text
    return res.json()["image_url"]


async def _arena(client: AsyncClient, headers: dict[str, str], **fields) -> dict:
    res = await client.post(API, json={"name": "Old Harbor", **fields}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


async def _track(client: AsyncClient, headers: dict[str, str], title: str) -> dict:
    body = {"title": title, "url": f"https://music.example.org/{title}.mp3"}
    return (await client.post("/api/music/tracks", json=body, headers=headers)).json()


def _files(user_id: str) -> list[str]:
    return [name for name in os.listdir(deck_art_dir(user_id)) if name != "drafts"]


async def test_background_is_cropped_kept_replaced_and_removed(client: AsyncClient):
    # Arrange
    await _configure_server()
    user_id, headers = await _auth_headers("arena-image")

    # Act: a square upload becomes 16:9 and belongs to the arena once it is saved
    draft = await _upload(client, headers)
    with Image.open(data_url_to_local_path(draft)) as img:
        assert img.width * 9 == pytest.approx(img.height * 16, abs=16)
    arena = await _arena(client, headers, style="noir", image_draft_url=draft)
    url = f"{API}/{arena['id']}"

    # Assert: saving without a draft keeps it, a new one replaces it, removing deletes the file
    assert "/drafts/" not in arena["image_url"]
    kept = (await client.put(url, json={"name": "Pier"}, headers=headers)).json()
    assert (kept["name"], kept["style"], kept["image_url"]) == (
        "Pier",
        "classic",
        arena["image_url"],
    )
    second = await _upload(client, headers)
    body = {"name": "Pier", "image_draft_url": second}
    replaced = (await client.put(url, json=body, headers=headers)).json()
    assert replaced["image_url"] != arena["image_url"]
    assert len(_files(user_id)) == 1
    body = {"name": "Pier", "remove_image": True}
    assert (await client.put(url, json=body, headers=headers)).json()["image_url"] is None
    assert _files(user_id) == []


async def test_music_is_one_track_or_a_playlist(client: AsyncClient):
    # Arrange
    await _configure_server()
    _, headers = await _auth_headers("arena-music")
    first, second = [await _track(client, headers, title) for title in ("drums", "flute")]
    body = {"name": "Duels", "shuffle": False, "track_ids": [second["id"], first["id"]]}
    playlist = (await client.post("/api/music/playlists", json=body, headers=headers)).json()

    # Act
    single = await _arena(client, headers, music={"kind": "track", "id": first["id"]})
    several = await _arena(client, headers, music={"kind": "playlist", "id": playlist["id"]})

    # Assert
    assert [t["title"] for t in single["music"]["tracks"]] == ["drums"]
    assert [t["title"] for t in several["music"]["tracks"]] == ["flute", "drums"]
    assert several["music"]["shuffle"] is False

    # Act & Assert: deleted music leaves a silent arena
    await client.delete(f"/api/music/tracks/{first['id']}", headers=headers)
    listed = (await client.get(API, headers=headers)).json()["arenas"]
    assert listed[0]["music"] is None
    assert [t["title"] for t in listed[1]["music"]["tracks"]] == ["flute"]


async def test_invalid_and_foreign_input_is_rejected(client: AsyncClient):
    # Arrange
    await _configure_server()
    _, owner = await _auth_headers("arena-owner")
    _, other = await _auth_headers("arena-other")
    foreign_track = await _track(client, other, "secret")
    foreign_draft = await _upload(client, other)
    arena = await _arena(client, owner)

    # Act & Assert
    for fields, status in (
        ({"name": "  "}, 400),
        ({"style": "unknown"}, 422),
        ({"music": {"kind": "track", "id": foreign_track["id"]}}, 400),
        ({"music": {"kind": "playlist", "id": "missing"}}, 400),
        ({"image_draft_url": foreign_draft}, 400),
    ):
        res = await client.post(API, json={"name": "X", **fields}, headers=owner)
        assert res.status_code == status, fields
    url = f"{API}/{arena['id']}"
    assert (await client.put(url, json={"name": "X"}, headers=other)).status_code == 404
    assert (await client.delete(url, headers=other)).status_code == 404
    assert (await client.get(API, headers=other)).json()["arenas"] == []
    assert os.path.exists(data_url_to_local_path(foreign_draft))


async def test_number_of_arenas_is_limited(client: AsyncClient):
    await _configure_server()
    _, headers = await _auth_headers("arena-many")
    with patch("backend.engine.cards.arenas.count_arenas", new=AsyncMock(return_value=MAX_ARENAS)):
        res = await client.post(API, json={"name": "One more"}, headers=headers)
    assert res.status_code == 400


def test_image_prompt_keeps_the_format_rules_for_long_prompts():
    prompt = arena_image_prompt("x" * 5000)
    assert len(prompt) <= 1500
    assert "Wide 16:9" in prompt and prompt.endswith("no letters.")


async def test_generated_background_is_a_wide_scene(client: AsyncClient):
    # Arrange
    await _configure_server()
    user_id, headers = await _auth_headers("arena-draw")
    seen: list[dict] = []

    async def draw(**kwargs):
        seen.append(kwargs)
        path = os.path.join(kwargs["target_dir"], "bg.png")
        with open(path, "wb") as handle:
            handle.write(_image((16, 9)))
        return local_path_to_data_url(path)

    # Act
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image", side_effect=draw
    ):
        body = {"name": "Old Harbor", "style": "noir", "image_style": "ink"}
        res = await client.post(f"{API}/image/draft", json=body, headers=headers)

    # Assert
    assert res.status_code == 200, res.text
    assert f"decks/{user_id}/drafts/" in res.json()["image_url"]
    assert seen[0]["entity_type"] == "SCENE"
    assert all(text in seen[0]["prompt"] for text in ("Old Harbor", "noir", "Wide 16:9"))


async def test_prompt_suggestion_describes_a_wide_background(client: AsyncClient):
    await _configure_server()
    _, headers = await _auth_headers("arena-prompt")
    llm = AsyncMock()
    llm.aexecute_simple_task.return_value = '"A foggy pier"'
    with patch(
        "backend.api.routes.cards_art_draft_api.small_llm", return_value=(llm, "small-model")
    ):
        res = await client.post(
            f"{API}/image/suggest-prompt", json={"name": "Old Harbor"}, headers=headers
        )
    assert res.json() == {"prompt": "A foggy pier"}
    asked = llm.aexecute_simple_task.call_args.kwargs["user_prompt"]
    assert "Old Harbor" in asked and "16:9" in asked and "2:3" not in asked


async def test_duel_is_played_in_the_chosen_arena(client: AsyncClient):
    # Arrange
    await _configure_server()
    _, headers = await _auth_headers("arena-duel")
    _, other = await _auth_headers("arena-duel-other")
    track = await _track(client, headers, "drums")
    arena = await _arena(client, headers, style="toon", music={"kind": "track", "id": track["id"]})
    foreign = await _arena(client, other)
    rival = await client.post(
        "/api/characters", json={"sheet": {"name": "Mira", "role": "Shark"}}, headers=headers
    )
    body = {
        "player_deck_id": "STARTER_EMBER_QUICK",
        "opponent_character_id": rival.json()["id"],
        "variant": "quick",
    }

    # Act
    with patch(
        "backend.api.routes.duels_api.generate_opponent_line", new=AsyncMock(return_value="Hi")
    ):
        plain = await client.post("/api/duels", json=body, headers=headers)
        chosen = await client.post(
            "/api/duels", json={**body, "arena_id": arena["id"]}, headers=headers
        )
        denied = await client.post(
            "/api/duels", json={**body, "arena_id": foreign["id"]}, headers=headers
        )

    # Assert
    assert plain.json()["arena"] is None
    assert denied.status_code == 404
    assert chosen.status_code == 201, chosen.text
    url = f"/api/duels/{chosen.json()['id']}"
    resumed = (await client.get(url, headers=headers)).json()["arena"]
    assert (resumed["id"], resumed["style"]) == (arena["id"], "toon")
    assert resumed["music"]["tracks"][0]["title"] == "drums"

    # Act & Assert: a running duel survives the deletion of its arena
    assert (await client.delete(f"{API}/{arena['id']}", headers=headers)).status_code == 204
    res = await client.get(url, headers=headers)
    assert res.status_code == 200 and res.json()["arena"] is None


async def test_a_default_arena_is_imported_as_an_own_copy(client: AsyncClient):
    # Arrange
    await _configure_server()
    user_id, headers = await _auth_headers("arena-default")

    # Act
    listed = (await client.get(f"{API}/defaults", headers=headers)).json()["arenas"]
    res = await client.post(f"{API}/defaults/boneyard", headers=headers)

    # Assert
    shown = next(arena for arena in listed if arena["key"] == "boneyard")
    assert shown["image_url"].startswith("data:image/webp;base64,")
    assert res.status_code == 201, res.text
    arena = res.json()
    assert (arena["name"], arena["style"], arena["music"]) == ("Boneyard", "eldritch", None)
    assert arena["image_prompt"] and _files(user_id) == [os.path.basename(arena["image_url"])]
    assert (await client.get(API, headers=headers)).json()["arenas"] == [arena]
    # Deleting the copy leaves the default arena alone.
    await client.delete(f"{API}/{arena['id']}", headers=headers)
    assert _files(user_id) == [] and (arena_defaults.DEFAULTS_DIR / "boneyard.webp").is_file()
    assert (await client.post(f"{API}/defaults/unknown", headers=headers)).status_code == 404
    with patch("backend.engine.cards.arenas.MAX_ARENAS", 0):
        full = await client.post(f"{API}/defaults/boneyard", headers=headers)
    assert full.status_code == 400 and _files(user_id) == []


async def test_the_music_of_a_default_arena_lands_in_my_music(
    client: AsyncClient, monkeypatch, tmp_path
):
    # Arrange: a playlist of a link and a file, and a single track
    folder = tmp_path / "defaults"
    folder.mkdir()
    link = {"title": "Dirge", "artist": "Jane", "url": "https://music.example.org/dirge.mp3"}
    fog = {"title": "Fog", "file": "fog.mp3"}
    (folder / "fog.mp3").write_bytes(b"ID3" + b"x" * 40)
    for key, music in {
        "graves": {"name": "Graves", "shuffle": False, "tracks": [link, fog]},
        "solo": {"tracks": [link]},
    }.items():
        (folder / f"{key}.json").write_text(json.dumps({"name": key, "music": music}))
    monkeypatch.setattr(arena_defaults, "DEFAULTS_DIR", folder)
    await _configure_server()
    user_id, headers = await _auth_headers("arena-default-music")
    uploads = tmp_path / "music_uploads" / user_id

    # Act: no room for the file, then the import, then once more
    with patch("backend.engine.music.library.quota_bytes", return_value=10):
        full = await client.post(f"{API}/defaults/graves", headers=headers)
    left = (await client.get("/api/music", headers=headers)).json()
    graves = (await client.post(f"{API}/defaults/graves", headers=headers)).json()
    again = (await client.post(f"{API}/defaults/graves", headers=headers)).json()
    solo = (await client.post(f"{API}/defaults/solo", headers=headers)).json()

    # Assert
    assert full.status_code == 400 and "upload space" in full.json()["detail"]
    assert left["tracks"] == [] and left["playlists"] == []
    assert (graves["music"]["name"], graves["music"]["shuffle"]) == ("Graves", False)
    assert [track["title"] for track in graves["music"]["tracks"]] == ["Dirge", "Fog"]
    assert graves["music"]["tracks"][1]["url"].startswith("/api/music/files/")
    assert again["music"]["id"] == graves["music"]["id"]
    assert (solo["music"]["kind"], solo["music"]["name"]) == ("track", "Dirge")
    library = (await client.get("/api/music", headers=headers)).json()
    assert len(library["tracks"]) == 2 and len(library["playlists"]) == 1
    assert len(list(uploads.iterdir())) == 1
    listed = (await client.get(f"{API}/defaults", headers=headers)).json()["arenas"]
    assert {arena["key"]: arena["music"] for arena in listed} == {
        "graves": "Graves",
        "solo": "Dirge",
    }


def test_every_shipped_arena_is_valid_and_broken_files_are_left_out(monkeypatch, tmp_path):
    # Assert: each file of the server loads
    files = sorted(path.stem for path in arena_defaults.DEFAULTS_DIR.glob("*.json"))
    assert files and list(arena_defaults.load_default_arenas()) == files

    # Arrange
    monkeypatch.setattr(arena_defaults, "DEFAULTS_DIR", tmp_path)
    for name, text in {
        "good": '{"name": "Plain"}',
        "path": '{"name": "A", "image": "../secret.png"}',
        "missing": '{"name": "A", "image": "none.webp"}',
        "design": '{"name": "A", "style": "unknown"}',
        "no_audio": '{"name": "A", "music": {"tracks": [{"title": "T", "file": "none.mp3"}]}}',
        "unnamed": '{"name": "A", "music": {"tracks": []}}',
        "syntax": "{",
    }.items():
        (tmp_path / f"{name}.json").write_text(text, encoding="utf-8")

    # Act & Assert
    assert list(arena_defaults.load_default_arenas()) == ["good"]
