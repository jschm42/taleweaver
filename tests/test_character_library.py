"""The player's character library: CRUD, owner checks, portraits and ``.twe`` round trips.

Spec: docs/specs/selectable_protagonists.md (section 6).
"""

import io
import os

import pytest
from PIL import Image

from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.engine.adventures.entity_bundle import (
    EntityBundle,
    pack_entity_bundle,
    unpack_entity_bundle,
)
from backend.engine.characters import library
from backend.models.user import User
from tests.conftest import TestSessionLocal

API = "/api/characters"


@pytest.fixture(autouse=True)
def _data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 30, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


async def _user(username: str) -> dict:
    async with TestSessionLocal() as db:
        db.add(User(username=username, hashed_password="x", role="user"))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _create(client, headers, **sheet) -> dict:
    resp = await client.post(API, json={"sheet": {"name": "Ilva", **sheet}}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _upload(client, headers, character_id: str, data: bytes):
    files = {"file": ("p.png", data, "image/png")}
    return await client.post(f"{API}/{character_id}/portrait/upload", files=files, headers=headers)


# --- CRUD -------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_list_update_and_delete(client):
    # Arrange
    headers = await _user("lib_owner")
    created = await _create(client, headers, role="Mage", tags=["Mage"], id="EVIL")

    # Act
    listed = await client.get(API, headers=headers)
    updated = await client.put(
        f"{API}/{created['id']}",
        json={"sheet": {"name": "Ilva the Wise", "profile_image": "/data/x.png"}},
        headers=headers,
    )
    deleted = await client.delete(f"{API}/{created['id']}", headers=headers)
    after = await client.get(f"{API}/{created['id']}", headers=headers)

    # Assert
    assert created["sheet"]["id"] == created["id"]
    assert created["sheet"]["tags"] == ["mage"]
    assert [c["id"] for c in listed.json()] == [created["id"]]
    assert updated.json()["sheet"]["name"] == "Ilva the Wise"
    assert updated.json()["sheet"].get("profile_image") is None
    assert deleted.status_code == 204
    assert after.status_code == 404


@pytest.mark.asyncio
async def test_other_users_character_answers_404(client):
    # Arrange
    owner = await _user("lib_a")
    other = await _user("lib_b")
    created = await _create(client, owner)
    path = f"{API}/{created['id']}"

    # Act
    responses = [
        await client.get(path, headers=other),
        await client.put(path, json={"sheet": {"name": "X"}}, headers=other),
        await client.delete(path, headers=other),
        await client.post(f"{path}/duplicate", headers=other),
        await client.get(f"{path}/export", headers=other),
        await _upload(client, other, created["id"], _png()),
    ]

    # Assert
    assert [r.status_code for r in responses] == [404] * len(responses)
    assert (await client.get(API, headers=other)).json() == []


@pytest.mark.asyncio
async def test_nameless_character_and_full_library_are_rejected(client, monkeypatch):
    # Arrange
    headers = await _user("lib_full")
    monkeypatch.setattr("backend.api.routes.user_character_access.MAX_LIBRARY_CHARACTERS", 1)

    # Act
    nameless = await client.post(API, json={"sheet": {"name": "  "}}, headers=headers)
    await _create(client, headers)
    full = await client.post(API, json={"sheet": {"name": "Two"}}, headers=headers)

    # Assert
    assert nameless.status_code == 400
    assert full.status_code == 400


@pytest.mark.asyncio
async def test_skills_are_saved_with_the_sheet(client):
    # Arrange
    headers = await _user("lib_skills")
    created = await _create(client, headers)
    talent = {"id": "PICK_LOCKS", "name": "Pick locks", "on_use_script": "tw.vars.set('x', 1)"}
    attack = {"id": "BACKSTAB", "name": "Backstab", "on_success_script": "pass"}

    # Act
    resp = await client.put(
        f"{API}/{created['id']}",
        json={"sheet": {"name": "Ilva", "talents": [talent], "special_actions": [attack]}},
        headers=headers,
    )

    # Assert
    assert resp.status_code == 200, resp.text
    sheet = resp.json()["sheet"]
    assert [t["id"] for t in sheet["talents"]] == ["PICK_LOCKS"]
    assert [a["id"] for a in sheet["special_actions"]] == ["BACKSTAB"]


@pytest.mark.parametrize(
    "skills",
    [
        {"talents": [{"id": "BAD", "name": "Bad", "on_use_script": "def ("}]},
        {"special_actions": [{"id": "BAD", "name": "Bad", "on_failure_script": "if"}]},
        {"talents": [{"id": "SAME", "name": "A"}, {"id": "same", "name": "B"}]},
    ],
)
@pytest.mark.asyncio
async def test_broken_skills_are_rejected_on_create_and_update(client, skills):
    # Arrange
    headers = await _user("lib_bad_skills")
    created = await _create(client, headers)

    # Act
    new = await client.post(API, json={"sheet": {"name": "X", **skills}}, headers=headers)
    updated = await client.put(
        f"{API}/{created['id']}", json={"sheet": {"name": "X", **skills}}, headers=headers
    )
    stored = await client.get(f"{API}/{created['id']}", headers=headers)

    # Assert
    assert new.status_code == 400
    assert updated.status_code == 400
    assert stored.json()["sheet"]["name"] == "Ilva"


# --- portraits --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_upload_stores_portrait_in_the_users_folder_and_replaces_the_old(client, _data_dir):
    # Arrange
    headers = await _user("lib_portrait")
    created = await _create(client, headers)

    # Act
    first = (await _upload(client, headers, created["id"], _png())).json()
    second = (await _upload(client, headers, created["id"], _png())).json()
    rejected = await _upload(client, headers, created["id"], b"<svg></svg>")

    # Assert
    url = second["sheet"]["profile_image"]
    folder = _data_dir / "characters"
    files = [p for p in folder.rglob("*") if p.is_file()]
    assert url != first["sheet"]["profile_image"]
    assert url.startswith("/data/characters/")
    assert len(files) == 1
    assert rejected.status_code == 400


@pytest.mark.asyncio
async def test_generate_uses_style_and_user_folder(client, monkeypatch):
    # Arrange
    headers = await _user("lib_draw")
    created = await _create(client, headers, appearance="silver hair")
    seen: dict = {}

    async def _fake_draw(**kwargs):
        seen.update(kwargs)
        return library.store_portrait(_user_id(kwargs["target_dir"]), _png(), "png")

    monkeypatch.setattr(
        "backend.api.routes.user_character_portrait.MediaEngine.generate_entity_image",
        _fake_draw,
    )

    # Act
    resp = await client.post(
        f"{API}/{created['id']}/portrait/generate",
        json={"image_style": "ink wash painting"},
        headers=headers,
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert resp.json()["image_style"] == "ink wash painting"
    assert "silver hair" in seen["prompt"]
    assert "ink wash painting" in (seen["style_instruction"] or "")
    assert seen["target_dir"].endswith(os.path.join("characters", _user_id(seen["target_dir"])))
    assert resp.json()["sheet"]["profile_image"].startswith("/data/characters/")


def _user_id(target_dir: str) -> str:
    return os.path.basename(target_dir.rstrip(os.sep))


# --- .twe -------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_export_import_and_duplicate_keep_sheet_and_portrait(client):
    # Arrange
    headers = await _user("lib_twe")
    created = await _create(client, headers, role="Rogue", talents=[{"id": "SNEAK", "name": "S"}])
    await _upload(client, headers, created["id"], _png())

    # Act
    exported = await client.get(f"{API}/{created['id']}/export", headers=headers)
    bundle = unpack_entity_bundle(exported.content)
    files = {"file": ("ilva.twe", exported.content, "application/zip")}
    imported = (await client.post(f"{API}/import", files=files, headers=headers)).json()
    copy = (await client.post(f"{API}/{created['id']}/duplicate", headers=headers)).json()

    # Assert
    assert "id" not in bundle.entity and "profile_image" not in bundle.entity
    assert bundle.image_bytes
    assert imported["id"] != created["id"]
    assert imported["sheet"]["role"] == "Rogue"
    assert imported["sheet"]["talents"][0]["id"] == "SNEAK"
    assert imported["sheet"]["profile_image"].startswith("/data/characters/")
    assert imported["warnings"] == []
    assert copy["sheet"]["name"] == "Ilva (copy)"
    assert copy["sheet"]["profile_image"] != imported["sheet"]["profile_image"]


@pytest.mark.asyncio
async def test_legacy_protagonist_bundle_is_mapped_with_a_warning(client):
    # Arrange
    headers = await _user("lib_legacy")
    legacy = {
        "name": "Old Hero",
        "max_hp": 140,
        "hp": 20,
        "stats": {"talents": [{"id": "BASH", "name": "Bash"}]},
        "starting_inventory": ["SWORD"],
    }
    data = pack_entity_bundle(EntityBundle("protagonist", legacy, None, None))
    wrong_kind = pack_entity_bundle(EntityBundle("npc", {"name": "N"}, None, None))

    # Act
    resp = await client.post(
        f"{API}/import", files={"file": ("old.twe", data, "application/zip")}, headers=headers
    )
    rejected = await client.post(
        f"{API}/import", files={"file": ("n.twe", wrong_kind, "application/zip")}, headers=headers
    )

    # Assert
    sheet = resp.json()["sheet"]
    assert resp.status_code == 201
    assert sheet["hp"] == 140
    assert sheet["talents"][0]["id"] == "BASH"
    assert len(resp.json()["warnings"]) == 1
    assert rejected.status_code == 400


def test_remove_portrait_never_touches_files_outside_the_users_folder(_data_dir):
    # Arrange
    outside = _data_dir / "adventures" / "keep.png"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(_png())

    # Act
    library.remove_portrait("someone", "/data/adventures/keep.png")

    # Assert
    assert outside.exists()
