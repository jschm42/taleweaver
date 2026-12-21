"""The player's own music: tracks, profiles, preferences, owner checks and URL rules.

Spec: docs/specs/player_music.md.
"""

import pytest

from backend.core.auth import create_access_token
from backend.engine.music.catalog import (
    MusicInputError,
    check_track_url,
    mask_track_url,
    normalize_situations,
)
from backend.models.user import User
from tests.conftest import TestSessionLocal

API = "/api/music"
URL = "https://music.example.org/rest/stream?id=1"


async def _user(username: str) -> dict:
    async with TestSessionLocal() as db:
        db.add(User(username=username, hashed_password="x", role="user"))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _track(client, headers, title="Theme", url=URL) -> dict:
    resp = await client.post(f"{API}/tracks", json={"title": title, "url": url}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- URL rules --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["https://a.example/x.mp3", "http://localhost:4533/rest/stream?id=1", "http://127.0.0.1/a.ogg"],
)
def test_playable_urls_are_accepted(url):
    assert check_track_url(f"  {url} ") == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://example.org/a.mp3",
        "javascript:alert(1)",
        "data:audio/mp3;base64,AAAA",
        "file:///etc/passwd",
        "https://",
        "https://a.example/a b.mp3",
        "https://a.example/" + "x" * 2001,
    ],
)
def test_unplayable_urls_are_refused(url):
    with pytest.raises(MusicInputError):
        check_track_url(url)


def test_mask_hides_credentials():
    masked = mask_track_url("https://bob:secret@nd.example/rest/stream?u=bob&t=abc&s=salt&id=7")

    assert "secret" not in masked
    assert "abc" not in masked
    assert "salt" not in masked
    assert "id=7" in masked


def test_situations_keep_known_playlists_only():
    raw = {"explore": "a", "combat": "zzz", "tavern": "a"}

    assert normalize_situations(raw, {"a", "b"}) == {"explore": "a"}


# --- API --------------------------------------------------------------------------------------


async def _playlist(client, headers, name="Forest", track_ids=()) -> dict:
    resp = await client.post(
        f"{API}/playlists", json={"name": name, "track_ids": list(track_ids)}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_profiles_choose_a_playlist_per_situation(client):
    # Arrange
    headers = await _user("music_owner")
    explore = await _track(client, headers, "Forest")
    combat = await _track(client, headers, "Battle", "https://music.example.org/battle.ogg")
    calm = await _playlist(client, headers, "Calm", [explore["id"]])
    fight = await _playlist(client, headers, "Fight", [combat["id"]])
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "Fantasy", "situations": {"explore": calm["id"], "combat": fight["id"]}},
        headers=headers,
    )
    profile_id = profile.json()["id"]

    # Act
    prefs = await client.put(
        f"{API}/preferences", json={"mode": "fill", "profile_id": profile_id}, headers=headers
    )
    active = await client.get(f"{API}/active", headers=headers)
    library = await client.get(API, headers=headers)

    # Assert
    assert profile.json()["situations"] == {"explore": calm["id"], "combat": fight["id"]}
    assert prefs.json() == {"mode": "fill", "profile_id": profile_id, "playlist_id": None}
    body = active.json()
    assert body["source"] == {"kind": "profile", "id": profile_id, "name": "Fantasy"}
    assert [t["title"] for t in body["situations"]["explore"]["tracks"]] == ["Forest"]
    assert body["situations"]["combat"]["tracks"][0]["url"].endswith("battle.ogg")
    assert library.json()["preferences"]["profile_id"] == profile_id
    assert len(library.json()["tracks"]) == 2


@pytest.mark.asyncio
async def test_a_single_playlist_plays_as_the_exploring_music(client):
    headers = await _user("music_single_playlist")
    track = await _track(client, headers)
    playlist = await _playlist(client, headers, "Everything", [track["id"]])

    prefs = await client.put(
        f"{API}/preferences", json={"mode": "own", "playlist_id": playlist["id"]}, headers=headers
    )
    active = await client.get(f"{API}/active", headers=headers)
    choices = await client.get(f"{API}/choices", headers=headers)

    assert prefs.json()["playlist_id"] == playlist["id"]
    assert active.json()["source"]["kind"] == "playlist"
    assert list(active.json()["situations"]) == ["explore"]
    assert [p["id"] for p in choices.json()["playlists"] if not p["promoted"]] == [playlist["id"]]
    assert choices.json()["preferences"]["playlist_id"] == playlist["id"]


@pytest.mark.asyncio
async def test_adventure_mode_plays_nothing_of_ones_own(client):
    headers = await _user("music_adventure_only")
    track = await _track(client, headers)
    playlist = await _playlist(client, headers, "P", [track["id"]])
    await client.put(
        f"{API}/preferences",
        json={"mode": "adventure", "playlist_id": playlist["id"]},
        headers=headers,
    )

    active = await client.get(f"{API}/active", headers=headers)

    assert active.json() == {"mode": "adventure", "source": None, "situations": {}}


@pytest.mark.asyncio
async def test_deleting_a_track_removes_it_from_playlists(client):
    headers = await _user("music_delete")
    keep = await _track(client, headers, "Keep")
    gone = await _track(client, headers, "Gone")
    playlist = await _playlist(client, headers, "P", [keep["id"], gone["id"]])

    deleted = await client.delete(f"{API}/tracks/{gone['id']}", headers=headers)
    library = await client.get(API, headers=headers)

    assert deleted.status_code == 204
    stored = next(p for p in library.json()["playlists"] if p["id"] == playlist["id"])
    assert stored["track_ids"] == [keep["id"]]


@pytest.mark.asyncio
async def test_deleting_the_active_choice_clears_the_preference(client):
    headers = await _user("music_profile_delete")
    profile = await client.post(f"{API}/profiles", json={"name": "P"}, headers=headers)
    profile_id = profile.json()["id"]
    playlist = await _playlist(client, headers, "L")
    await client.put(
        f"{API}/preferences", json={"mode": "own", "profile_id": profile_id}, headers=headers
    )

    await client.delete(f"{API}/profiles/{profile_id}", headers=headers)
    after_profile = (await client.get(API, headers=headers)).json()["preferences"]
    await client.put(
        f"{API}/preferences", json={"mode": "own", "playlist_id": playlist["id"]}, headers=headers
    )
    await client.delete(f"{API}/playlists/{playlist['id']}", headers=headers)
    after_playlist = (await client.get(API, headers=headers)).json()["preferences"]

    assert after_profile == {"mode": "own", "profile_id": None, "playlist_id": None}
    assert after_playlist == {"mode": "own", "profile_id": None, "playlist_id": None}


@pytest.mark.asyncio
async def test_deleting_a_playlist_takes_it_out_of_profiles(client):
    headers = await _user("music_playlist_delete")
    playlist = await _playlist(client, headers, "Gone")
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "P", "situations": {"explore": playlist["id"]}},
        headers=headers,
    )

    await client.delete(f"{API}/playlists/{playlist['id']}", headers=headers)
    library = await client.get(API, headers=headers)

    stored = next(p for p in library.json()["profiles"] if p["id"] == profile.json()["id"])
    assert stored["situations"] == {}


@pytest.mark.asyncio
async def test_playlist_fields_are_cleaned(client):
    headers = await _user("music_playlist_fields")
    track = await _track(client, headers)

    saved = await client.post(
        f"{API}/playlists",
        json={
            "name": "  Night  ",
            "description": "Line one  \n\n  line two",
            "link_url": "https://artist.example.org/someone",
            "shuffle": False,
            "track_ids": [track["id"], "unknown", track["id"]],
        },
        headers=headers,
    )
    bad_link = await client.post(
        f"{API}/playlists", json={"name": "X", "link_url": "javascript:alert(1)"}, headers=headers
    )

    body = saved.json()
    assert body["name"] == "Night"
    assert body["description"] == "Line one\n\nline two"
    assert body["link_url"] == "https://artist.example.org/someone"
    assert body["shuffle"] is False
    assert body["track_ids"] == [track["id"]]
    assert body["promoted"] is False
    assert bad_link.status_code == 400


@pytest.mark.asyncio
async def test_invalid_input_answers_400(client):
    headers = await _user("music_invalid")

    bad_url = await client.post(
        f"{API}/tracks", json={"title": "X", "url": "http://example.org/a.mp3"}, headers=headers
    )
    no_title = await client.post(f"{API}/tracks", json={"title": " ", "url": URL}, headers=headers)
    no_name = await client.post(f"{API}/profiles", json={"name": ""}, headers=headers)
    no_playlist_name = await client.post(f"{API}/playlists", json={"name": ""}, headers=headers)
    bad_mode = await client.put(f"{API}/preferences", json={"mode": "loud"}, headers=headers)

    assert bad_url.status_code == 400
    assert no_title.status_code == 400
    assert no_name.status_code == 400
    assert no_playlist_name.status_code == 400
    assert bad_mode.status_code == 422


@pytest.mark.asyncio
async def test_other_players_rows_answer_404(client):
    owner = await _user("music_owner_a")
    other = await _user("music_other_b")
    track = await _track(client, owner)
    playlist = await _playlist(client, owner, "Mine", [track["id"]])
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "Mine", "situations": {"explore": playlist["id"]}},
        headers=owner,
    )
    profile_id = profile.json()["id"]

    edit = await client.put(
        f"{API}/tracks/{track['id']}", json={"title": "Stolen", "url": URL}, headers=other
    )
    delete = await client.delete(f"{API}/tracks/{track['id']}", headers=other)
    profile_edit = await client.put(
        f"{API}/profiles/{profile_id}", json={"name": "X"}, headers=other
    )
    playlist_edit = await client.put(
        f"{API}/playlists/{playlist['id']}", json={"name": "X"}, headers=other
    )
    playlist_delete = await client.delete(f"{API}/playlists/{playlist['id']}", headers=other)
    adopt = await client.put(
        f"{API}/preferences", json={"mode": "fill", "profile_id": profile_id}, headers=other
    )
    adopt_playlist = await client.put(
        f"{API}/preferences", json={"mode": "fill", "playlist_id": playlist["id"]}, headers=other
    )
    foreign = await _playlist(client, other, "Copy", [track["id"]])
    foreign_profile = await client.post(
        f"{API}/profiles",
        json={"name": "Copy", "situations": {"explore": playlist["id"]}},
        headers=other,
    )
    other_library = await client.get(API, headers=other)

    assert edit.status_code == 404
    assert delete.status_code == 404
    assert profile_edit.status_code == 404
    assert playlist_edit.status_code == 404
    assert playlist_delete.status_code == 404
    assert adopt.status_code == 404
    assert adopt_playlist.status_code == 404
    assert foreign["track_ids"] == []
    assert foreign_profile.json()["situations"] == {}
    assert other_library.json()["tracks"] == []
    assert [p for p in other_library.json()["playlists"] if not p["promoted"]] == [foreign]
