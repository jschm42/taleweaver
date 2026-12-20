"""Provider song links (Suno) and promoted playlists of the player's own music.

Spec: docs/specs/player_music.md. No request leaves the test: ``fetch_page`` is replaced.
"""

import json

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.engine.music import link_providers, promoted
from backend.engine.music.link_providers import FetchedPage, provider_for
from backend.models.user import User
from backend.models.user_music import UserMusicPlaylist, UserMusicTrack
from tests.conftest import TestSessionLocal

API = "/api/music"
SONG_ID = "0f8c2b1e-1a2b-4c3d-8e9f-0123456789ab"
SHARE = "https://suno.com/s/uG67x8X6F90XUff1"
PAGE = '<html><head><meta property="og:title" content="Misty Forest | Suno"></head></html>'


async def _user(username: str) -> dict:
    async with TestSessionLocal() as db:
        db.add(User(username=username, hashed_password="x", role="user"))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.fixture
def suno_site(monkeypatch):
    """A fake suno.com: the share link redirects to the song page, which has a title."""
    requested: list[str] = []

    async def fake_fetch(url: str) -> FetchedPage:
        requested.append(url)
        if url == "https://suno.com/s/uG67x8X6F90XUff1":
            return FetchedPage(307, f"/song/{SONG_ID}?sh=uG67x8X6F90XUff1", "")
        if url == f"https://suno.com/song/{SONG_ID}":
            return FetchedPage(200, None, PAGE)
        return FetchedPage(404, None, "")

    monkeypatch.setattr(link_providers, "fetch_page", fake_fetch)
    return requested


@pytest.mark.parametrize(
    ("url", "is_suno"),
    [
        (SHARE, True),
        (f"https://suno.com/song/{SONG_ID}", True),
        (f"https://cdn1.suno.ai/{SONG_ID}.mp3", True),
        ("https://suno.com/@someone", False),
        ("http://suno.com/s/abcdef", False),
        ("https://evil.example/s/abcdef", False),
        ("https://music.example.org/a.mp3", False),
    ],
)
def test_suno_links_are_recognized(url, is_suno):
    assert (provider_for(url) is not None) is is_suno


@pytest.mark.asyncio
async def test_a_suno_share_link_becomes_a_playable_track(client, suno_site):
    headers = await _user("music_suno")

    resp = await client.post(f"{API}/tracks", json={"url": SHARE}, headers=headers)

    track = resp.json()
    assert resp.status_code == 200, resp.text
    assert track["kind"] == "suno"
    assert track["url"] == f"https://cdn1.suno.ai/{SONG_ID}.mp3"
    assert track["source_url"] == f"https://suno.com/song/{SONG_ID}"
    assert track["title"] == "Misty Forest"
    assert all(url.startswith("https://suno.com/") for url in suno_site)


@pytest.mark.asyncio
async def test_saving_an_unchanged_suno_link_does_not_look_it_up_again(client, suno_site):
    headers = await _user("music_suno_edit")
    track = (await client.post(f"{API}/tracks", json={"url": SHARE}, headers=headers)).json()
    suno_site.clear()

    resp = await client.put(
        f"{API}/tracks/{track['id']}",
        json={"title": "Renamed", "url": track["source_url"]},
        headers=headers,
    )

    assert resp.json()["title"] == "Renamed"
    assert resp.json()["url"] == track["url"]
    assert suno_site == []


@pytest.mark.asyncio
async def test_a_dead_suno_link_answers_400(client, suno_site):
    headers = await _user("music_suno_dead")

    resp = await client.post(
        f"{API}/tracks", json={"url": "https://suno.com/s/doesNotExist"}, headers=headers
    )

    assert resp.status_code == 400
    assert "Suno" in resp.json()["detail"]


# --- promoted playlists -----------------------------------------------------------------------


def _promoted_file(tmp_path, playlists) -> str:
    path = tmp_path / "promoted.json"
    path.write_text(json.dumps({"playlists": playlists}), encoding="utf-8")
    return str(path)


PROMOTED = [
    {
        "key": "background",
        "name": "Background Songs",
        "description": "Made for TaleWeaver.",
        "link_url": "https://suno.com/@taleweaver",
        "tracks": [
            {"url": SHARE},
            {"title": "Stream", "url": "https://music.example.org/a.mp3"},
            {"title": "Broken", "url": "http://insecure.example/a.mp3"},
        ],
    },
    {"key": "BAD KEY", "name": "Skipped"},
]


@pytest.mark.asyncio
async def test_promoted_playlists_are_imported_and_shown_to_everyone(client, suno_site, tmp_path):
    # Arrange
    path = _promoted_file(tmp_path, PROMOTED)
    headers = await _user("music_promoted_viewer")

    # Act
    async with TestSessionLocal() as db:
        count = await promoted.sync_promoted_playlists(db, path)
    library = (await client.get(API, headers=headers)).json()

    # Assert
    assert count == 1
    shown = [p for p in library["playlists"] if p["promoted"]]
    assert [p["name"] for p in shown] == ["Background Songs"]
    assert shown[0]["link_url"] == "https://suno.com/@taleweaver"
    assert [t["title"] for t in shown[0]["tracks"]] == ["Misty Forest", "Stream"]
    assert all(t["promoted"] for t in shown[0]["tracks"])
    assert library["tracks"] == []


@pytest.mark.asyncio
async def test_promoted_playlists_cannot_be_changed_but_can_be_chosen(client, suno_site, tmp_path):
    path = _promoted_file(tmp_path, PROMOTED)
    headers = await _user("music_promoted_user")
    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, path)
    playlist = next(p for p in (await client.get(API, headers=headers)).json()["playlists"])

    edit = await client.put(
        f"{API}/playlists/{playlist['id']}", json={"name": "X"}, headers=headers
    )
    delete = await client.delete(f"{API}/playlists/{playlist['id']}", headers=headers)
    track_delete = await client.delete(f"{API}/tracks/{playlist['track_ids'][0]}", headers=headers)
    chosen = await client.put(
        f"{API}/preferences", json={"mode": "own", "playlist_id": playlist["id"]}, headers=headers
    )
    active = await client.get(f"{API}/active", headers=headers)

    assert edit.status_code == 404
    assert delete.status_code == 404
    assert track_delete.status_code == 404
    assert chosen.status_code == 200
    assert len(active.json()["situations"]["explore"]["tracks"]) == 2


@pytest.mark.asyncio
async def test_resync_keeps_ids_and_removes_what_the_file_dropped(suno_site, tmp_path):
    first = _promoted_file(tmp_path, PROMOTED)
    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, first)
        before = (await db.execute(select(UserMusicPlaylist.id))).scalars().all()
    suno_site.clear()

    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, first)
        again = (await db.execute(select(UserMusicPlaylist.id))).scalars().all()
    lookups_on_resync = list(suno_site)
    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, _promoted_file(tmp_path, []))
        playlists = (await db.execute(select(UserMusicPlaylist))).scalars().all()
        tracks = (
            (await db.execute(select(UserMusicTrack).where(UserMusicTrack.user_id.is_(None))))
            .scalars()
            .all()
        )

    assert again == before
    assert lookups_on_resync == []
    assert [p for p in playlists if p.user_id is None] == []
    assert tracks == []


def test_the_shipped_promoted_file_is_valid():
    with open(promoted.PROMOTED_FILE, encoding="utf-8") as handle:
        raw = json.load(handle)

    assert isinstance(raw, dict) and isinstance(raw.get("playlists"), list)
    entries = promoted.load_promoted_file()
    assert len(entries) == len(raw["playlists"])
    assert all(entry.get("tracks") for entry in entries)
