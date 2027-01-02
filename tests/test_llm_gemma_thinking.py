"""Gemma 4 reasoning: `<|channel>thought ... <channel|>` blocks and their off switches."""

import pytest

from backend.core.llm_router import GameMasterLLM
from backend.core.llm_stream_filters import (
    _THINK_CLOSE,
    _THINK_OPEN,
    ThinkTagStripper,
    extract_thinking_blocks,
    strip_thinking_blocks,
)
from backend.models.user import User

CHANNEL_BLOCK = "<|channel>thought\nLet me think.<channel|>"
CHANNEL_TAIL = "thought\n<channel|>"  # the opener stays in the prompt, the engine drops it


def _stream(chunks: list[str]) -> str:
    stripper = ThinkTagStripper()
    return "".join(stripper.feed(chunk) for chunk in chunks)


@pytest.mark.parametrize(
    ("chunks", "expected"),
    [
        (["The door opens."], "The door opens."),
        ([_THINK_OPEN, "hmm", _THINK_CLOSE, "The door opens."], "The door opens."),
        ([CHANNEL_BLOCK + "The door opens."], "The door opens."),
        (
            ["<|chan", "nel>tho", "ught\nLet me ", "think.<channel|>", "The door opens."],
            "The door opens.",
        ),
        ([CHANNEL_TAIL, "The door opens."], "The door opens."),
        (["<|channel>thought\nnever closed"], ""),
        ([_THINK_OPEN + "never closed"], ""),
    ],
)
def test_stream_strips_reasoning_blocks(chunks, expected):
    assert _stream(chunks) == expected


def test_strip_and_extract_channel_block():
    text = CHANNEL_BLOCK + "The door opens."
    assert strip_thinking_blocks(text) == "The door opens."
    assert extract_thinking_blocks(text) == "Let me think."


def test_strip_channel_closed_without_its_opener():
    # Gemma 4's chat template primes the opener, so only the tail reaches the client.
    assert strip_thinking_blocks(CHANNEL_TAIL + "The door opens.") == "The door opens."


def test_clean_and_extract_thinking_tags_handle_gemma():
    text = CHANNEL_BLOCK + "The door opens."
    assert GameMasterLLM.clean_thinking_tags(text) == "The door opens."
    assert GameMasterLLM.extract_thinking(text) == "Let me think."


def _router(monkeypatch, provider: str, llm_settings: dict):
    user = User(username="tester", llm_settings=llm_settings, encrypted_api_keys={})
    monkeypatch.setattr(
        "backend.core.llm_router.GameMasterLLM._get_decrypted_key",
        lambda self, provider: "test-key",
    )
    monkeypatch.setattr("backend.core.custom_openai.validate_custom_url", lambda url: url)
    return GameMasterLLM(user, provider=provider)


def test_ollama_gemma_disables_thinking_with_the_think_field(monkeypatch):
    router = _router(monkeypatch, "ollama", {"ollama_url": "http://localhost:11434"})
    kwargs = {"model": "gemma4:26b", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)
    assert kwargs["think"] is False
    assert "thinking" not in kwargs


def test_ollama_gemma_enables_thinking_with_the_think_field(monkeypatch):
    router = _router(monkeypatch, "ollama", {"small_enable_thinking": True})
    kwargs = {"model": "gemma-4-31b-it", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)
    assert kwargs["think"] is True
    assert "thinking" not in kwargs


def test_custom_openai_gemma_disables_thinking_with_reasoning_effort(monkeypatch):
    router = _router(
        monkeypatch,
        "custom_openai",
        {"custom_openai_url": "http://127.0.0.1:11434/v1"},
    )
    kwargs = {"model": "gemma4:26b", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)
    assert kwargs["extra_body"]["reasoning_effort"] == "none"
    assert "think" not in kwargs


def test_json_mode_suppresses_gemma_thinking(monkeypatch):
    router = _router(monkeypatch, "ollama", {"small_enable_thinking": True})
    kwargs = {"model": "gemma4:31b", "max_tokens": 4000}
    router._suppress_default_thinking(kwargs)
    assert kwargs["think"] is False


def test_non_gemma_models_keep_the_generic_thinking_parameter(monkeypatch):
    router = _router(monkeypatch, "ollama", {"small_enable_thinking": True})
    kwargs = {"model": "qwen3.8:27b", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)
    assert kwargs["thinking"] == {"type": "enabled", "budget_tokens": router.max_thinking_tokens}
    assert "think" not in kwargs
