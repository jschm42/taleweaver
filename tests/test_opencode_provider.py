"""OpenCode Zen as an LLM provider: endpoint routing, JSON mode and model discovery.

No test touches the network: LiteLLM is monkeypatched and discovery runs on
``httpx.MockTransport``.
"""

import httpx
import pytest

from backend.core.llm_provider_config import (
    apply_provider_endpoint,
    normalize_model,
    uses_json_mode_fallback,
)
from backend.core.llm_router import GameMasterLLM
from backend.models.user import User
from backend.services.model_discovery.classify import classify_opencode
from backend.services.model_discovery.fetchers import DiscoveryError, fetch_opencode

OPENCODE_BASE = "https://opencode.ai/zen/v1"


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_apply_provider_endpoint_routes_opencode_to_zen_base():
    # Arrange
    kwargs: dict = {}

    # Act
    apply_provider_endpoint(
        kwargs,
        provider="opencode",
        api_key="sk-zen-test",
        api_base=None,
        kimi_api_base="https://api.moonshot.ai/v1",
        minimax_api_base="https://api.minimax.io/v1",
        opencode_api_base=OPENCODE_BASE,
    )

    # Assert
    assert kwargs["custom_llm_provider"] == "openai"
    assert kwargs["api_base"] == OPENCODE_BASE
    assert kwargs["api_key"] == "sk-zen-test"


def test_apply_provider_endpoint_keeps_opencode_base_for_openrouter_like_key():
    # Arrange
    kwargs: dict = {}

    # Act
    apply_provider_endpoint(
        kwargs,
        provider="opencode",
        api_key="sk-or-v1-looks-like-openrouter",
        api_base=None,
        kimi_api_base="https://api.moonshot.ai/v1",
        minimax_api_base="https://api.minimax.io/v1",
        opencode_api_base=OPENCODE_BASE,
    )

    # Assert
    assert kwargs["api_base"] == OPENCODE_BASE


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-haiku-4-5", "claude-haiku-4-5"),
        ("opencode/claude-haiku-4-5", "claude-haiku-4-5"),
        ("openai/gpt-6-sol", "gpt-6-sol"),
    ],
)
def test_normalize_model_strips_opencode_wrappers(model, expected):
    assert normalize_model("opencode", model) == expected


def test_opencode_uses_json_mode_fallback():
    assert uses_json_mode_fallback("opencode", "gemini-3.6-flash") is True


def test_router_sends_opencode_model_to_zen_with_decrypted_key(monkeypatch):
    # Arrange
    user = User(
        username="tester",
        llm_settings={},
        encrypted_api_keys={"opencode": "encrypted-placeholder"},
    )
    monkeypatch.setattr(
        "backend.core.llm_router.GameMasterLLM._get_decrypted_key",
        lambda self, provider: "sk-zen-test",
    )
    router = GameMasterLLM(user, provider="opencode")
    captured: dict = {}

    class _Msg:
        content = "ok"

    class _Choice:
        message = _Msg()

    class _Resp:
        choices = [_Choice()]

        @staticmethod
        def model_dump():
            return {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Resp()

    monkeypatch.setattr("backend.core.llm_router.litellm.completion", fake_completion)

    # Act
    out = router.execute_simple_task(
        system_prompt="sys", user_prompt="hello", model="claude-haiku-4-5"
    )

    # Assert
    assert out == "ok"
    assert captured["model"] == "claude-haiku-4-5"
    assert captured["custom_llm_provider"] == "openai"
    assert captured["api_base"] == OPENCODE_BASE
    assert captured["api_key"] == "sk-zen-test"


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ({"id": "a", "type": "chat"}, {"llm"}),
        ({"id": "b", "type": "image"}, {"image"}),
        ({"id": "c", "type": "embedding"}, set()),
        ({"id": "d", "type": "transcription"}, set()),
        ({"id": "e", "modalities": {"output": ["image"]}}, {"image"}),
        ({"id": "f", "modalities": {"output": ["text"]}}, {"llm"}),
        ({"id": "g"}, {"llm"}),
    ],
)
def test_classify_opencode(item, expected):
    assert classify_opencode(item) == expected


@pytest.mark.asyncio
async def test_fetch_opencode_keeps_chat_models_with_human_labels():
    # Arrange
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "claude-haiku-4-5", "name": "Claude Haiku 4.5", "type": "chat"},
                    {"id": "text-embed", "name": "Embedder", "type": "embedding"},
                ],
            },
        )

    # Act
    async with _client(handler) as client:
        models = await fetch_opencode(client, "sk-zen-test", OPENCODE_BASE)

    # Assert
    assert seen["url"] == f"{OPENCODE_BASE}/models"
    assert seen["auth"] == "Bearer sk-zen-test"
    assert [(m.id, m.label, set(m.kinds)) for m in models] == [
        ("claude-haiku-4-5", "Claude Haiku 4.5", {"llm"})
    ]


@pytest.mark.asyncio
async def test_fetch_opencode_rejected_key_raises_discovery_error():
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    # Act / Assert
    async with _client(handler) as client:
        with pytest.raises(DiscoveryError, match="401"):
            await fetch_opencode(client, "bad-key", OPENCODE_BASE)
