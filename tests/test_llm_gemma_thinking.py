"""Gemma 4 reasoning: `<|channel>thought ... <channel|>` blocks and their off switches."""

import pytest
from pydantic import BaseModel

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


class _Delta:
    def __init__(self, content: str) -> None:
        self.content = content


class _Choice:
    def __init__(self, content: str) -> None:
        self.delta = _Delta(content)


class _Chunk:
    def __init__(self, content: str) -> None:
        self.choices = [_Choice(content)]


async def _through_filter(chunks: list[str]) -> str:
    """Runs text chunks through the async filter the router wraps around every stream."""
    from backend.core.llm_stream_filters import clean_stream_thinking

    async def source():
        for chunk in chunks:
            yield _Chunk(chunk)

    text = ""
    async for chunk in clean_stream_thinking(source()):
        text += chunk.choices[0].delta.content or ""
    return text


@pytest.mark.parametrize(
    ("chunks", "expected"),
    [
        # A suffix that is only a partial marker is text, not a marker, once the stream is over.
        (["The path forks at the ", "<"], "The path forks at the <"),
        (["The path forks at the ", "<c"], "The path forks at the <c"),
        (["Heading east, then <chan"], "Heading east, then <chan"),
        # The word `thought` is only held because a primed channel may follow it.
        (["It was only a ", "thought"], "It was only a thought"),
        # Markers still work, including one split across chunks.
        (
            ["<|chan", "nel>tho", "ught\nLet me ", "think.<channel|>", "The door opens."],
            "The door opens.",
        ),
        (["thought\n<channel|>The door opens."], "The door opens."),
        # A stray closer inside one buffer no longer swallows the answer in front of it.
        (["The door opens.<channel|>"], "The door opens."),
        (["The door opens.<chan", "nel|>"], "The door opens."),
        (["<|channel>thought\nx<channel|>The door.<channel|>"], "The door."),
    ],
)
async def test_stream_end_does_not_drop_held_text(chunks, expected):
    assert await _through_filter(chunks) == expected


async def test_stream_end_inside_an_open_channel_stays_hidden():
    # A truncated answer that never closed its thought channel must not leak the reasoning.
    assert await _through_filter(["<|channel>thought\nReasoning that ", "never closes"]) == ""
    assert await _through_filter(["a", "b"]) == "ab"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A stray closing marker after the answer: only the marker goes, the answer stays.
        ("The door opens.<channel|>", "The door opens."),
        (CHANNEL_BLOCK + "The door.<channel|>", "The door."),
        ('{"kind":"other"}<channel|>', '{"kind":"other"}'),
        ("The door opens.<channel|> And it closes again.", "The door opens. And it closes again."),
        # The primed channel tail is still reasoning, with and without reasoning behind it.
        (CHANNEL_TAIL + "The door opens.", "The door opens."),
        ("thought\nLet me think.<channel|>The door opens.", "The door opens."),
        # A sentence that merely begins with the word is not reasoning.
        ("thought about the door.<channel|>", "thought about the door."),
        ("Thoughts of home filled her.<channel|>", "Thoughts of home filled her."),
    ],
)
def test_strip_keeps_the_text_in_front_of_a_stray_channel_close(text, expected):
    assert strip_thinking_blocks(text) == expected


def test_thought_is_held_back_only_before_the_answer_starts():
    # The primed channel can only sit in front of the answer, so a later `thought` is a word.
    assert _stream(["thought"]) == ""
    assert _stream(["thought", "\n<channel|>The door opens."]) == "The door opens."
    assert _stream(["She had a single", " thought"]) == "She had a single thought"


def test_flush_releases_the_primed_word_but_not_an_open_channel():
    primed_word = ThinkTagStripper()
    assert primed_word.feed("Thought") == ""  # it may still turn out to be the primed channel
    assert primed_word.flush() == "Thought"

    open_channel = ThinkTagStripper()
    assert open_channel.feed("<|channel>thought\nReasoning that ") == ""
    assert open_channel.flush() == ""


def test_flush_releases_a_trailing_partial_marker():
    stripper = ThinkTagStripper()
    assert stripper.feed("Heading east, then <") == "Heading east, then "
    assert stripper.flush() == "<"


def test_other_providers_keep_the_generic_gemma_thinking_parameter(monkeypatch):
    """Gemma 4 is only special-cased for Ollama and the OpenAI-compatible provider."""
    router = _router(monkeypatch, "gemini", {"small_enable_thinking": True})
    kwargs = {"model": "google/gemma-4-31b-it", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)

    assert kwargs["thinking"] == {"type": "enabled", "budget_tokens": router.max_thinking_tokens}
    assert "think" not in kwargs
    assert "extra_body" not in kwargs


def test_other_providers_send_nothing_when_gemma_thinking_is_off(monkeypatch):
    router = _router(monkeypatch, "gemini", {})
    kwargs = {"model": "google/gemma-4-31b-it", "max_tokens": 800}
    router._apply_thinking_settings(kwargs)
    assert "thinking" not in kwargs

    router._suppress_default_thinking(kwargs)
    assert "thinking" not in kwargs
    assert "extra_body" not in kwargs


class _Mechanics(BaseModel):
    kind: str = "other"
    target: str = ""


def test_ollama_gemma_structured_request_carries_the_schema_in_the_prompt(monkeypatch):
    """Ollama < 0.21.1 drops `format` while `think=false` is set (ollama#15260)."""
    router = _router(monkeypatch, "ollama", {"ollama_url": "http://localhost:11434"})
    request = router._build_structured_request(
        "Interpret.", "I open the door.", _Mechanics, "gemma4:26b"
    )

    assert request.json_mode is True
    assert "response_format" not in request.kwargs
    assert "SCHEMA" in request.kwargs["messages"][0]["content"]
    assert request.kwargs["think"] is False


def test_ollama_non_gemma_structured_request_keeps_the_schema(monkeypatch):
    router = _router(monkeypatch, "ollama", {"ollama_url": "http://localhost:11434"})
    request = router._build_structured_request(
        "Interpret.", "I open the door.", _Mechanics, "llama3.2"
    )

    assert request.json_mode is False
    assert request.kwargs["response_format"] is _Mechanics
    assert "think" not in request.kwargs
