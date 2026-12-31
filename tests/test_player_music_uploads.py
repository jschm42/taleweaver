"""Audio uploads of the player's own music: checks, quota, signed links, the blocked folder.

Spec: docs/specs/player_music.md.
"""

import os
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.engine.music.catalog import MusicInputError
from backend.engine.music.uploads import check_audio_upload, signed_file_url
from backend.main import SafeStaticFiles
from backend.models.user import User
from tests.conftest import TestSessionLocal

API = "/api/music"
MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 2048


async def _user(username: str) -> dict:
    async with TestSessionLocal() as db:
        db.add(User(username=username, hashed_password="x", role="user"))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.fixture
def data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "MUSIC_UPLOADS_ENABLED", True)
    return tmp_path


async def _upload(client, headers, name="Night Watch.mp3", data=MP3):
    return await client.post(
        f"{API}/uploads", files={"file": (name, data, "audio/mpeg")}, headers=headers
    )


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("song.mp3", b""),
        ("song.exe", MP3),
        ("song.mp3", b"<html>not audio</html>"),
        ("../../song.mp3", b"MZ\x90\x00" * 10),
    ],
)
def test_non_audio_uploads_are_refused(name, data):
    with pytest.raises(MusicInputError):
        check_audio_upload(name, data)


@pytest.mark.asyncio
async def test_an_upload_becomes_a_track_with_a_signed_link(client, data_dir):
    headers = await _user("music_upload")

    resp = await _upload(client, headers)
    track = resp.json()
    played = await client.get(track["url"])
    tampered = await client.get(track["url"].replace("sig=", "sig=0"))

    assert resp.status_code == 200, resp.text
    assert track["kind"] == "upload"
    assert track["title"] == "Night Watch"
    assert track["file_size"] == len(MP3)
    assert track["url"].startswith(f"/api/music/files/{track['id']}?exp=")
    assert played.status_code == 200
    assert played.content == MP3
    assert played.headers["content-type"].startswith("audio/mpeg")
    assert tampered.status_code == 404
    stored = os.listdir(data_dir / "music_uploads")
    assert len(stored) == 1


@pytest.mark.asyncio
async def test_an_expired_link_answers_404(client, data_dir):
    headers = await _user("music_upload_expired")
    track = (await _upload(client, headers)).json()

    old = signed_file_url(track["id"], now=0)
    query = parse_qs(urlsplit(old).query)
    resp = await client.get(old)

    assert int(query["exp"][0]) < 10**6
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_deleting_an_uploaded_track_removes_the_file(client, data_dir):
    headers = await _user("music_upload_delete")
    track = (await _upload(client, headers)).json()

    await client.delete(f"{API}/tracks/{track['id']}", headers=headers)
    played = await client.get(track["url"])

    assert played.status_code == 404
    user_dirs = list((data_dir / "music_uploads").iterdir())
    assert all(not list(d.iterdir()) for d in user_dirs)


@pytest.mark.asyncio
async def test_quota_and_switch_are_enforced(client, data_dir, monkeypatch):
    headers = await _user("music_upload_quota")
    monkeypatch.setattr(settings, "MUSIC_UPLOAD_QUOTA_MB", 1)
    big = b"ID3" + b"\x00" * (700 * 1024)

    first = await _upload(client, headers, "a.mp3", big)
    second = await _upload(client, headers, "b.mp3", big)
    monkeypatch.setattr(settings, "MUSIC_UPLOADS_ENABLED", False)
    off = await _upload(client, headers, "c.mp3", MP3)

    assert first.status_code == 200
    assert second.status_code == 400
    assert off.status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "music_uploads/u1/a.mp3",
        "MUSIC_UPLOADS/u1/a.mp3",
        "x/../music_uploads/u1/a.mp3",
        "tts_streams/abc",
    ],
)
def test_the_data_mount_refuses_the_upload_folder(path):
    assert SafeStaticFiles._is_blocked(path.lower())


def test_the_data_mount_still_serves_other_files():
    assert not SafeStaticFiles._is_blocked("adventures/library/t/visuals/a.png")
