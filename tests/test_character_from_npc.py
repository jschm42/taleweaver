"""Copying an adventure NPC into "My characters".

Spec: docs/specs/selectable_protagonists.md (section 6.3).
"""

import io
import os

import pytest
import uuid6
from PIL import Image
from sqlalchemy import select

from backend.core.auth import create_access_token
from backend.core.config import settings
from backend.engine.characters.from_npc import SPECIAL_ATTACKS_LEFT_OUT
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.user_character import UserCharacter
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal

API = "/api/characters"


@pytest.fixture(autouse=True)
def _data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path


async def _user(username: str) -> tuple[str, dict]:
    user_id = str(uuid6.uuid7())
    async with TestSessionLocal() as db:
        db.add(User(id=user_id, username=username, hashed_password="x", role="user"))
        await db.commit()
    return user_id, {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _adventure(owner_id: str, **npc_fields) -> str:
    """An adventure with the NPC ``MARA`` and the object ``KEY``."""
    template_id = str(uuid6.uuid7())
    npc = {
        "name": "Mara",
        "description": "A smuggler.",
        "current_scene_id": "DOCKS",
        "entity_type": "NPC",
        **npc_fields,
    }
    async with TestSessionLocal() as db:
        db.add(AdventureTemplate(id=template_id, owner_id=owner_id, title="Harbor", plot="Plot"))
        db.add(WorldEntity(id="MARA", template_id=template_id, **npc))
        db.add(
            WorldEntity(
                id="KEY",
                template_id=template_id,
                entity_type="OBJECT",
                name="Key",
                description="Old.",
                current_scene_id="DOCKS",
            )
        )
        await db.commit()
    return template_id


async def _copy(client, headers, template_id: str, npc_id: str = "MARA"):
    payload = {"template_id": template_id, "npc_id": npc_id}
    return await client.post(f"{API}/from-npc", json=payload, headers=headers)


@pytest.mark.asyncio
async def test_copy_takes_profile_vitals_and_absolute_attributes(client):
    owner, headers = await _user("npc_copy_owner")
    template_id = await _adventure(
        owner,
        npc_type="HUMANOID",
        goal="Find the manifest.",
        character="Wry.",
        appearance="wool coat",
        voice="Aoede",
        hp=85,
        max_hp=110,
        stamina=90,
        stat_modifier_strength=14,
        stat_modifier_armor_class=3,
        metadata_json={"companion": {"recruitable": True}},
    )

    resp = await _copy(client, headers, template_id)

    assert resp.status_code == 201, resp.text
    body = resp.json()
    sheet = body["sheet"]
    assert body["warnings"] == []
    assert sheet["id"] == body["id"]
    assert (sheet["name"], sheet["goal"], sheet["character"]) == (
        "Mara",
        "Find the manifest.",
        "Wry.",
    )
    assert (sheet["appearance"], sheet["voice"]) == ("wool coat", "Aoede")
    assert sheet["teaser"] == "A smuggler."
    # The maximum wins over the current value; unset vitals and attributes use the defaults.
    assert (sheet["hp"], sheet["stamina"], sheet["mana"]) == (110, 90, 100)
    # The attribute column is an absolute score, the armor class a modifier on 10.
    assert (sheet["strength"], sheet["dexterity"], sheet["armor_class"]) == (14, 10, 13)
    assert sheet["tags"] == ["humanoid", "companion"]
    listed = await client.get(API, headers=headers)
    assert [card["id"] for card in listed.json()] == [body["id"]]


@pytest.mark.asyncio
async def test_long_description_becomes_a_teaser_cut_at_a_word(client):
    owner, headers = await _user("npc_copy_teaser")
    template_id = await _adventure(owner, description="word " * 100)

    sheet = (await _copy(client, headers, template_id)).json()["sheet"]

    assert len(sheet["teaser"]) <= 160
    assert sheet["teaser"].endswith("word…")


@pytest.mark.asyncio
async def test_portrait_is_an_own_file(client, _data_dir):
    owner, headers = await _user("npc_copy_portrait")
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 30, 30)).save(buffer, format="PNG")
    source = _data_dir / "adventures" / "mara.png"
    source.parent.mkdir()
    source.write_bytes(buffer.getvalue())
    template_id = await _adventure(owner, image_url="/data/adventures/mara.png")

    body = (await _copy(client, headers, template_id)).json()

    url = body["sheet"]["profile_image"]
    assert url.startswith(f"/data/characters/{owner}/")
    assert (_data_dir / os.path.relpath(url, "/data")).read_bytes() == buffer.getvalue()
    await client.delete(f"{API}/{body['id']}", headers=headers)
    assert source.exists()


@pytest.mark.asyncio
async def test_warns_about_left_out_special_attacks_and_a_missing_portrait(client):
    owner, headers = await _user("npc_copy_warnings")
    template_id = await _adventure(
        owner,
        image_url="/data/adventures/gone.png",
        metadata_json={"special_actions": [{"id": "SLASH", "name": "Slash"}]},
    )

    body = (await _copy(client, headers, template_id)).json()

    assert body["warnings"] == [SPECIAL_ATTACKS_LEFT_OUT, "The portrait could not be copied."]
    assert body["sheet"]["special_actions"] == []
    assert body["sheet"]["profile_image"] is None


@pytest.mark.asyncio
async def test_only_npcs_of_own_adventures(client):
    owner, headers = await _user("npc_copy_mine")
    _, other_headers = await _user("npc_copy_other")
    template_id = await _adventure(owner)

    assert (await _copy(client, other_headers, template_id)).status_code == 404
    assert (await _copy(client, headers, template_id, "KEY")).status_code == 404
    assert (await _copy(client, headers, template_id, "NOBODY")).status_code == 404
    async with TestSessionLocal() as db:
        rows = await db.execute(select(UserCharacter).where(UserCharacter.user_id == owner))
        assert rows.scalars().all() == []


@pytest.mark.asyncio
async def test_full_library_rejects_the_copy(client, monkeypatch):
    owner, headers = await _user("npc_copy_full")
    template_id = await _adventure(owner)
    monkeypatch.setattr("backend.api.routes.user_character_access.MAX_LIBRARY_CHARACTERS", 0)

    resp = await _copy(client, headers, template_id)

    assert resp.status_code == 400
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "characters"))
