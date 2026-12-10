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


def test_situations_keep_known_tracks_only():
    raw = {"explore": ["a", "zzz", "a", "b"], "combat": "a", "tavern": ["a"]}

    assert normalize_situations(raw, {"a", "b"}) == {"explore": ["a", "b"]}


# --- API --------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tracks_profiles_and_active_playlist(client):
    # Arrange
    headers = await _user("music_owner")
    explore = await _track(client, headers, "Forest")
    combat = await _track(client, headers, "Battle", "https://music.example.org/battle.ogg")
    profile = await client.post(
        f"{API}/profiles",
        json={
            "name": "Fantasy",
            "situations": {"explore": [explore["id"], "unknown"], "combat": [combat["id"]]},
        },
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
    assert profile.json()["situations"] == {
        "explore": [explore["id"]],
        "combat": [combat["id"]],
    }
    assert prefs.json() == {"mode": "fill", "profile_id": profile_id}
    situations = active.json()["profile"]["situations"]
    assert [t["title"] for t in situations["explore"]] == ["Forest"]
    assert situations["combat"][0]["url"] == "https://music.example.org/battle.ogg"
    assert library.json()["preferences"]["profile_id"] == profile_id
    assert len(library.json()["tracks"]) == 2


@pytest.mark.asyncio
async def test_adventure_mode_plays_no_profile(client):
    headers = await _user("music_adventure_only")
    track = await _track(client, headers)
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "P", "situations": {"explore": [track["id"]]}},
        headers=headers,
    )
    await client.put(
        f"{API}/preferences",
        json={"mode": "adventure", "profile_id": profile.json()["id"]},
        headers=headers,
    )

    active = await client.get(f"{API}/active", headers=headers)

    assert active.json() == {"mode": "adventure", "profile": None}


@pytest.mark.asyncio
async def test_deleting_a_track_removes_it_from_profiles(client):
    headers = await _user("music_delete")
    keep = await _track(client, headers, "Keep")
    gone = await _track(client, headers, "Gone")
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "P", "situations": {"explore": [keep["id"], gone["id"]]}},
        headers=headers,
    )

    deleted = await client.delete(f"{API}/tracks/{gone['id']}", headers=headers)
    library = await client.get(API, headers=headers)

    assert deleted.status_code == 204
    stored = next(p for p in library.json()["profiles"] if p["id"] == profile.json()["id"])
    assert stored["situations"] == {"explore": [keep["id"]]}


@pytest.mark.asyncio
async def test_deleting_the_active_profile_clears_the_preference(client):
    headers = await _user("music_profile_delete")
    profile = await client.post(f"{API}/profiles", json={"name": "P"}, headers=headers)
    profile_id = profile.json()["id"]
    await client.put(
        f"{API}/preferences", json={"mode": "own", "profile_id": profile_id}, headers=headers
    )

    await client.delete(f"{API}/profiles/{profile_id}", headers=headers)
    library = await client.get(API, headers=headers)

    assert library.json()["preferences"] == {"mode": "own", "profile_id": None}


@pytest.mark.asyncio
async def test_invalid_input_answers_400(client):
    headers = await _user("music_invalid")

    bad_url = await client.post(
        f"{API}/tracks", json={"title": "X", "url": "http://example.org/a.mp3"}, headers=headers
    )
    no_title = await client.post(f"{API}/tracks", json={"title": " ", "url": URL}, headers=headers)
    no_name = await client.post(f"{API}/profiles", json={"name": ""}, headers=headers)
    bad_mode = await client.put(f"{API}/preferences", json={"mode": "loud"}, headers=headers)

    assert bad_url.status_code == 400
    assert no_title.status_code == 400
    assert no_name.status_code == 400
    assert bad_mode.status_code == 422


@pytest.mark.asyncio
async def test_other_players_rows_answer_404(client):
    owner = await _user("music_owner_a")
    other = await _user("music_other_b")
    track = await _track(client, owner)
    profile = await client.post(
        f"{API}/profiles",
        json={"name": "Mine", "situations": {"explore": [track["id"]]}},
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
    adopt = await client.put(
        f"{API}/preferences", json={"mode": "fill", "profile_id": profile_id}, headers=other
    )
    foreign = await client.post(
        f"{API}/profiles",
        json={"name": "Copy", "situations": {"explore": [track["id"]]}},
        headers=other,
    )
    other_library = await client.get(API, headers=other)

    assert edit.status_code == 404
    assert delete.status_code == 404
    assert profile_edit.status_code == 404
    assert adopt.status_code == 404
    assert foreign.json()["situations"] == {}
    assert other_library.json()["tracks"] == []
