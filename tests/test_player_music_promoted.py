"""Promoted playlists of the player's own music. Spec: docs/specs/player_music.md."""

import json

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.engine.music import promoted
from backend.models.user import User
from backend.models.user_music import UserMusicPlaylist, UserMusicTrack
from tests.conftest import TestSessionLocal

API = "/api/music"


async def _user(username: str) -> dict:
    async with TestSessionLocal() as db:
        db.add(User(username=username, hashed_password="x", role="user"))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


def _promoted_file(tmp_path, playlists) -> str:
    path = tmp_path / "promoted.json"
    path.write_text(json.dumps({"playlists": playlists}), encoding="utf-8")
    return str(path)


PROMOTED = [
    {
        "key": "background",
        "name": "Background Songs",
        "description": "Made for TaleWeaver.",
        "link_url": "https://artist.example.org/taleweaver",
        "tracks": [
            {"title": "Misty Forest", "url": "https://music.example.org/misty.mp3"},
            {"title": "Stream", "url": "https://music.example.org/a.mp3"},
            {"title": "Broken", "url": "http://insecure.example/a.mp3"},
        ],
    },
    {"key": "BAD KEY", "name": "Skipped"},
]


@pytest.mark.asyncio
async def test_promoted_playlists_are_imported_and_shown_to_everyone(client, tmp_path):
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
    assert shown[0]["link_url"] == "https://artist.example.org/taleweaver"
    assert [t["title"] for t in shown[0]["tracks"]] == ["Misty Forest", "Stream"]
    assert all(t["promoted"] for t in shown[0]["tracks"])
    assert library["tracks"] == []


@pytest.mark.asyncio
async def test_promoted_playlists_cannot_be_changed_but_can_be_chosen(client, tmp_path):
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
async def test_resync_keeps_ids_and_removes_what_the_file_dropped(tmp_path):
    first = _promoted_file(tmp_path, PROMOTED)
    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, first)
        before = (await db.execute(select(UserMusicPlaylist.id))).scalars().all()

    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, first)
        again = (await db.execute(select(UserMusicPlaylist.id))).scalars().all()
    async with TestSessionLocal() as db:
        await promoted.sync_promoted_playlists(db, _promoted_file(tmp_path, []))
        playlists = (await db.execute(select(UserMusicPlaylist))).scalars().all()
        tracks = (
            (await db.execute(select(UserMusicTrack).where(UserMusicTrack.user_id.is_(None))))
            .scalars()
            .all()
        )

    assert again == before
    assert [p for p in playlists if p.user_id is None] == []
    assert tracks == []


def test_the_shipped_promoted_file_is_valid():
    with open(promoted.PROMOTED_FILE, encoding="utf-8") as handle:
        shipped = json.load(handle)["playlists"]

    entries = promoted.load_promoted_file()

    assert len(entries) == len(shipped)
    assert all(entry.get("tracks") for entry in entries)
