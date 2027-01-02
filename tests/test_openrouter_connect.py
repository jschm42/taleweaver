"""Connecting to OpenRouter (OAuth with PKCE) and applying a suggested model set.

OpenRouter itself is replaced by ``httpx.MockTransport``; no test touches the network.
"""

import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from backend.core.auth import create_access_token, get_password_hash
from backend.core.config import settings
from backend.core.global_settings import read_server_settings
from backend.core.security import encryption_util
from backend.models.user import User
from backend.services.openrouter import model_sets, oauth
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

pytestmark = pytest.mark.asyncio

URL = "/api/settings/openrouter"
CALLBACK = "http://localhost:8000/openrouter/callback"


class FakeOpenRouter:
    """Records the requests and answers like OpenRouter."""

    def __init__(self):
        self.exchange_status = 200
        self.exchanged: list[dict] = []
        self.free_tier = True
        self.models = [
            {
                "id": ids[0],
                "name": f"Name of {ids[0]}",
                "pricing": {"prompt": "0.000001", "completion": "0.000002"},
            }
            for spec in model_sets.MODEL_SETS
            for ids in spec.candidates.values()
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/keys":
            self.exchanged.append(json.loads(request.content))
            return httpx.Response(self.exchange_status, json={"key": "sk-or-new"})
        if request.url.path == "/api/v1/key":
            return httpx.Response(200, json={"data": {"is_free_tier": self.free_tier}})
        return httpx.Response(200, json={"data": self.models})


@pytest.fixture
def openrouter(monkeypatch):
    fake = FakeOpenRouter()
    real_client = httpx.AsyncClient

    def mocked(**kwargs):
        return real_client(transport=httpx.MockTransport(fake), **kwargs)

    monkeypatch.setattr(oauth.httpx, "AsyncClient", mocked)
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    model_sets.clear_cache()
    yield fake
    model_sets.clear_cache()


async def _server():
    async with TestSessionLocal() as session:
        return await read_server_settings(session)


async def _start(auth_client, callback=CALLBACK) -> tuple[dict, dict]:
    response = await auth_client.post(f"{URL}/connect/start", json={"callback_url": callback})
    assert response.status_code == 200
    body = response.json()
    query = {k: v[0] for k, v in parse_qs(urlsplit(body["auth_url"]).query).items()}
    return body, query


async def test_connect_stores_the_key_encrypted(auth_client, openrouter):
    # Arrange
    body, query = await _start(auth_client)

    # Act
    response = await auth_client.post(
        f"{URL}/connect/complete",
        json={"flow": body["flow"], "code": "one-time", "state": query["state"]},
    )

    # Assert
    assert response.json() == {"connected": True, "needs_credits": True}
    sent = openrouter.exchanged[0]
    digest = hashlib.sha256(sent["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == query["code_challenge"]
    assert sent["code"] == "one-time"
    assert sent["code_verifier"] not in body["auth_url"] + body["flow"]
    stored = (await _server()).encrypted_api_keys["openrouter"]
    assert encryption_util.decrypt_key(stored) == "sk-or-new"
    assert "sk-or-new" not in response.text


async def test_connect_without_callback_uses_a_pasted_code(auth_client, openrouter):
    body, query = await _start(auth_client, callback=None)

    response = await auth_client.post(
        f"{URL}/connect/complete", json={"flow": body["flow"], "code": " shown-code "}
    )

    assert "callback_url" not in query
    assert response.status_code == 200
    assert openrouter.exchanged[0]["code"] == "shown-code"


@pytest.mark.parametrize(
    "callback",
    [
        "http://192.168.1.20:8000/openrouter/callback",
        "https://tales.example.org/elsewhere",
        "javascript://localhost/openrouter/callback",
        "https://user@tales.example.org/openrouter/callback",
    ],
    ids=["plain-http-lan", "wrong-path", "script", "userinfo"],
)
async def test_rejects_unusable_return_addresses(auth_client, openrouter, callback):
    response = await auth_client.post(f"{URL}/connect/start", json={"callback_url": callback})

    assert response.status_code == 400


async def test_rejects_foreign_and_expired_sign_ins(auth_client, openrouter, monkeypatch):
    # Arrange
    body, query = await _start(auth_client)
    foreign = oauth.start_connect("someone-else", None).flow
    monkeypatch.setattr(oauth, "FLOW_TTL_SECONDS", -1)
    expired, expired_query = await _start(auth_client)
    attempts = [
        {"flow": body["flow"], "code": "c", "state": "wrong"},
        {"flow": body["flow"], "code": "c"},
        {"flow": foreign, "code": "c"},
        {"flow": expired["flow"], "code": "c", "state": expired_query["state"]},
        {"flow": "garbage", "code": "c"},
        {"flow": encryption_util.encrypt_key("{}"), "code": "c"},
    ]

    # Act
    codes = [
        (await auth_client.post(f"{URL}/connect/complete", json=payload)).status_code
        for payload in attempts
    ]

    # Assert
    assert codes == [400] * len(attempts)
    assert openrouter.exchanged == []


async def test_rejected_code_keeps_the_old_key(auth_client, openrouter):
    async with TestSessionLocal() as session:
        await seed_server_settings(session, encrypted_api_keys={"openrouter": "old", "openai": "x"})
        await session.commit()
    openrouter.exchange_status = 403
    body, query = await _start(auth_client)

    response = await auth_client.post(
        f"{URL}/connect/complete",
        json={"flow": body["flow"], "code": "used", "state": query["state"]},
    )

    assert response.status_code == 400
    assert "start again" in response.json()["detail"]
    assert (await _server()).encrypted_api_keys == {"openrouter": "old", "openai": "x"}


async def test_environment_key_cannot_be_replaced(auth_client, openrouter, monkeypatch):
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "sk-env")

    response = await auth_client.post(f"{URL}/connect/start", json={})

    assert response.status_code == 403


async def test_status_reports_missing_credits(auth_client, openrouter, monkeypatch):
    before = (await auth_client.get(f"{URL}/status")).json()
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "sk-env")
    openrouter.free_tier = False

    after = (await auth_client.get(f"{URL}/status")).json()

    assert before == {"connected": False, "needs_credits": None}
    assert after == {"connected": True, "needs_credits": False}


async def test_model_sets_skip_retired_models(auth_client, openrouter):
    # Arrange: the first choice of the story model is gone, its successor is listed.
    first, second = next(s for s in model_sets.MODEL_SETS if s.id == "balanced").candidates["story"]
    openrouter.models = [m for m in openrouter.models if m["id"] != first]
    openrouter.models.append({"id": second, "name": "Next", "pricing": {"prompt": "0.000002"}})

    # Act
    sets = {s["id"]: s for s in (await auth_client.get(f"{URL}/model-sets")).json()}

    # Assert
    assert [s["id"] for s in sets.values() if s["recommended"]] == ["balanced"]
    story = next(m for m in sets["balanced"]["models"] if m["role"] == "story")
    assert story == {"role": "story", "id": second, "name": "Next"}
    assert sets["budget"]["cost_per_100_turns"] == 1.88


async def test_model_sets_work_without_the_catalog(auth_client, openrouter):
    openrouter.models = []

    sets = (await auth_client.get(f"{URL}/model-sets")).json()

    assert len(sets) == len(model_sets.MODEL_SETS)
    assert all(s["cost_per_100_turns"] is None for s in sets)
    assert all(m["id"] for s in sets for m in s["models"])


async def test_apply_replaces_models_and_keeps_other_settings(auth_client, openrouter):
    # Arrange
    async with TestSessionLocal() as session:
        await seed_server_settings(
            session,
            llm_settings={
                "small_model": "old",
                "small_model_provider": "openai",
                "small_openrouter_provider": "Groq",
                "small_max_tokens": 5000,
                "turns_before_compacting": 7,
            },
            t2i_settings={"simple_model": "sd", "simple_model_provider": "stable_diffusion"},
        )
        await session.commit()

    # Act
    response = await auth_client.post(
        f"{URL}/model-sets/apply", json={"set_id": "budget", "include_images": False}
    )

    # Assert
    assert response.status_code == 200
    server = await _server()
    llm = server.llm_settings
    passes = ("small", "complex", "generator", "play_agent", "compression")
    assert {llm[f"{p}_model_provider"] for p in passes} == {"openrouter"}
    assert all(llm[f"{p}_model"] for p in passes)
    assert llm["small_openrouter_provider"] == ""
    assert (llm["small_max_tokens"], llm["turns_before_compacting"]) == (5000, 7)
    assert server.t2i_settings["simple_model"] == "sd"

    await auth_client.post(f"{URL}/model-sets/apply", json={"set_id": "budget"})
    t2i = (await _server()).t2i_settings
    assert t2i["simple_model_provider"] == t2i["advanced_model_provider"] == "openrouter"


async def test_only_admins_may_connect(client, auth_client, openrouter):
    async with TestSessionLocal() as session:
        session.add(User(username="player", hashed_password=get_password_hash("pw"), role="user"))
        await session.commit()
    headers = {"Authorization": f"Bearer {create_access_token({'sub': 'player'})}"}

    responses = [
        await client.post(f"{URL}/connect/start", json={}, headers=headers),
        await client.post(
            f"{URL}/connect/complete", json={"flow": "x", "code": "y"}, headers=headers
        ),
        await client.get(f"{URL}/status", headers=headers),
        await client.get(f"{URL}/model-sets", headers=headers),
        await client.post(f"{URL}/model-sets/apply", json={"set_id": "budget"}, headers=headers),
    ]

    assert {r.status_code for r in responses} == {403}
