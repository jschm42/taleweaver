"""Request timeout per pass for every provider, and how often a timed-out request is repeated."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import litellm
import pytest

from backend.api.routes.config_api import TestLLMPayload as LLMTestPayload
from backend.api.routes.config_api import _build_test_llm_settings
from backend.core.config import settings
from backend.core.llm_router import GameMasterLLM
from backend.core.llm_timeouts import LLM_PASSES, resolve_pass_timeouts
from backend.engine.agent import agent_dialog
from backend.models.user import User


@pytest.fixture(autouse=True)
def server_defaults(monkeypatch):
    monkeypatch.setattr(settings, "INTELLIGENCE_TIMEOUT", 60)
    monkeypatch.setattr(settings, "WORLDBUILDING_TIMEOUT", 600)
    monkeypatch.setattr(settings, "STREAM_INITIAL_TIMEOUT", 40.0)
    monkeypatch.setattr(settings, "STREAM_CHUNK_TIMEOUT", 12.0)
    monkeypatch.setattr(GameMasterLLM, "_get_decrypted_key", lambda _self, _provider: "sk-test")


def _router(provider: str, category: str, **llm_settings) -> GameMasterLLM:
    user = User(username="timeouts", llm_settings=llm_settings)
    return GameMasterLLM(user, provider=provider, model_category=category)


@pytest.mark.parametrize(
    ("provider", "pass_key", "expected"),
    [
        ("openai", "small", (60, 40.0, 12.0)),
        ("openai", "generator", (600, 40.0, 12.0)),
        ("ollama", "complex", (300, 300.0, 300.0)),
        ("ollama", "generator", (600, 600.0, 600.0)),
    ],
)
def test_empty_setting_uses_the_server_defaults(provider, pass_key, expected):
    timeouts = resolve_pass_timeouts({f"{pass_key}_request_timeout": None}, pass_key, provider)
    assert (timeouts.request, timeouts.stream_initial, timeouts.stream_chunk) == expected


@pytest.mark.parametrize("pass_key", LLM_PASSES)
@pytest.mark.parametrize("provider", ["gemini", "ollama"])
def test_own_timeout_also_covers_streaming(pass_key, provider):
    router = _router(provider, pass_key, **{f"{pass_key}_request_timeout": 150})
    assert router.request_timeout == 150
    assert router.stream_initial_timeout == 150
    assert router.stream_chunk_timeout == 150


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize(
    ("provider", "category", "error", "expected_requests"),
    [
        ("openai", "small", httpx.ReadTimeout, 2),
        ("openai", "generator", httpx.ReadTimeout, 1),
        ("openrouter", "play_agent", httpx.ReadTimeout, 2),
        ("ollama", "small", httpx.ReadTimeout, 1),
        ("openai", "generator", httpx.ConnectTimeout, 4),
    ],
)
async def test_requests_sent_after_a_timeout(
    monkeypatch, mode, provider, category, error, expected_requests
):
    requests = []

    def fail(request):
        # LiteLLM also asks Ollama for model details; only the model requests count.
        if not request.url.path.endswith("/api/show"):
            requests.append(request)
        raise error("timeout", request=request)

    async def fail_async(request):
        fail(request)

    monkeypatch.setattr(litellm, "disable_aiohttp_transport", True)
    litellm.in_memory_llm_clients_cache.flush_cache()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _self, req: fail(req))
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", lambda _self, req: fail_async(req)
    )
    monkeypatch.setattr("backend.core.llm_router.time.sleep", lambda _seconds: None)
    monkeypatch.setattr("backend.core.llm_router.asyncio.sleep", AsyncMock())
    router = _router(provider, category)
    model = {"ollama": "ollama_chat/m", "openrouter": "openrouter/a/m"}.get(provider, "gpt-4o-mini")
    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": "hi"}],
        "api_key": "sk-test",
        "api_base": "http://127.0.0.1:9/v1",
    }

    with pytest.raises(litellm.Timeout):
        if mode == "sync":
            router._completion_with_openrouter_fallback(kwargs)
        else:
            await router._acompletion_with_openrouter_fallback(kwargs)

    litellm.in_memory_llm_clients_cache.flush_cache()
    assert len(requests) == expected_requests


def test_play_agent_uses_its_own_connection_and_the_token_limits_of_pass_1(monkeypatch):
    monkeypatch.setattr("backend.core.custom_openai.validate_custom_url", lambda url: url)
    llm_settings = {
        "small_max_tokens": 9000,
        "small_custom_openai_url": "http://pass1/v1",
        "small_custom_openai_timeout": 100,
        "play_agent_custom_openai_url": "http://agent/v1",
        "play_agent_custom_openai_timeout": 200,
        "small_openrouter_provider": "Groq",
        "play_agent_openrouter_provider": "Together",
    }
    router = _router("custom_openai", "play_agent", **llm_settings)
    assert router.api_base == "http://agent/v1"
    assert router.request_timeout == 200
    assert router.max_tokens == 9000
    assert _router("openrouter", "play_agent", **llm_settings).openrouter_provider == "Together"


def test_play_agent_without_any_url_keeps_the_endpoint_of_pass_1(monkeypatch):
    monkeypatch.setattr("backend.core.custom_openai.validate_custom_url", lambda url: url)
    router = _router("custom_openai", "play_agent", small_custom_openai_url="http://pass1/v1")
    assert router.api_base == "http://pass1/v1"


@pytest.mark.asyncio
async def test_agent_dialog_choice_runs_as_play_agent(monkeypatch):
    categories = []

    class FakeLLM:
        def __init__(self, user, provider, model_category):
            categories.append(model_category)

        async def aexecute_complex_task(self, **_kwargs):
            return None

    monkeypatch.setattr(agent_dialog, "GameMasterLLM", FakeLLM)
    monkeypatch.setattr(agent_dialog, "_recent_history", AsyncMock(return_value=""))
    monkeypatch.setattr(
        agent_dialog, "_build_agent_objective_and_walkthrough", lambda *_args: ("", "")
    )
    manager = SimpleNamespace(
        user=SimpleNamespace(llm_settings={}),
        adventure=SimpleNamespace(id="a"),
        state=None,
        game_id="g",
    )
    await agent_dialog._ask_model(manager, {"prompt": "Go?", "options": []}, {})
    assert categories == ["play_agent"]


@pytest.mark.asyncio
async def test_timeouts_survive_saving_and_defaults_are_served(auth_client):
    body = (await auth_client.get("/api/settings")).json()
    payload = body["llm_settings"]
    assert payload["small_request_timeout"] is None
    expected = {f"{name}_request_timeout": 700 + i for i, name in enumerate(LLM_PASSES)}

    response = await auth_client.post("/api/settings/llm", json={**payload, **expected})

    assert response.status_code == 200
    body = (await auth_client.get("/api/settings")).json()
    assert {key: body["llm_settings"][key] for key in expected} == expected
    defaults = body["available_constants"]["default_request_timeouts"]
    assert defaults["default"]["small"] == 60
    assert defaults["ollama"]["play_agent"] == 300

    too_long = {**payload, "complex_request_timeout": 3601}
    assert (await auth_client.post("/api/settings/llm", json=too_long)).status_code == 422


def test_model_test_uses_the_unsaved_timeout():
    payload = LLMTestPayload(
        model="llama3", provider="ollama", pass_key="generator", request_timeout=90
    )
    assert _build_test_llm_settings({}, payload)["generator_request_timeout"] == 90
