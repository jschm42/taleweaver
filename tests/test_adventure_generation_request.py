"""Story idea and settings of a failed generation stay available for another try (#224)."""

import pytest

from backend.api.routes.adventures import adventure_creation
from backend.core.auth import create_access_token
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from tests.conftest import TestSessionLocal

pytestmark = pytest.mark.asyncio

REQUEST = {
    "id": "retry-me",
    "title": "Glass Tide",
    "original_prompt": "A harbor mystery.",
    "rule_enforcement_mode": "story",
    "generation_strictness": "strict",
    "min_sequences": 2,
    "max_sequences": 4,
    "auto_validate_and_fix": False,
    "automatic_npc_voice_assignment": False,
    "automatic_cover_generation": True,
    "selected_tone": {"id": "horror", "name": "Horror"},
    "time_config": {"time_system": "calendar", "start_time": "21:30"},
}
URL = "/api/adventures/retry-me/generation-request"


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.fixture
async def generate(client, setup_test_db, monkeypatch):
    """Creates the adventure as `author`; the world generation itself is replaced."""
    async with TestSessionLocal() as db:
        for name in ("author", "stranger"):
            db.add(User(username=name, hashed_password="x", role="user"))
        await db.commit()
    monkeypatch.setattr("backend.core.database.AsyncSessionLocal", TestSessionLocal)

    async def run(world_generation):
        monkeypatch.setattr(adventure_creation, "_generate_world", world_generation)
        response = await client.post("/api/adventures/", json=REQUEST, headers=_headers("author"))
        assert response.status_code in (200, 201)

    return run


async def _template() -> AdventureTemplate:
    async with TestSessionLocal() as db:
        return await db.get(AdventureTemplate, "retry-me")


async def _time_out(_db, _user, _job):
    raise TimeoutError("Request timed out.")


async def _succeed(_db, _user, _job):
    return None


async def test_failed_generation_returns_every_setting(client, generate):
    await generate(_time_out)

    assert (await _template()).creation_status == "Failed"
    response = await client.get(URL, headers=_headers("author"))

    assert response.status_code == 200
    body = response.json()
    expected = {key: value for key, value in REQUEST.items() if key != "id"}
    assert {key: body[key] for key in expected} == expected


async def test_request_is_private_to_the_owner(client, generate):
    await generate(_time_out)
    assert (await client.get(URL, headers=_headers("stranger"))).status_code == 404


async def test_adventures_without_stored_request_use_their_columns(client, generate):
    await generate(_time_out)
    async with TestSessionLocal() as db:
        (await db.get(AdventureTemplate, "retry-me")).generation_request = None
        await db.commit()

    body = (await client.get(URL, headers=_headers("author"))).json()

    assert body["original_prompt"] == "A harbor mystery."
    assert body["generation_strictness"] == "strict"
    assert "min_sequences" not in body


async def test_successful_generation_drops_the_request(generate, monkeypatch):
    async def no_session(**_kwargs):
        return None

    monkeypatch.setattr(adventure_creation, "materialize_initial_session_from_template", no_session)
    await generate(_succeed)

    template = await _template()
    assert template.creation_status == "Ready"
    assert template.generation_request is None
