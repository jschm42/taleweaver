"""Token usage of all LLM calls of one player turn.

``start_turn_usage()`` binds a fresh ``TurnUsage`` to the current context; ``GameMasterLLM``
records every call into it. The turn's ``final`` event carries the summary (``llm_usage``) and
the log gets one ``gm.turn.pipeline.usage`` event. Calls outside a turn are not recorded.
"""

from __future__ import annotations

import math
from collections.abc import AsyncGenerator
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

INTERPRETER = "interpreter"
NARRATION = "narration"
OTHER = "other"

# Call phases of Pass 1; every other non-narration call (guardrail checks, memory, ...) is OTHER.
_GROUP_BY_PHASE = {
    "mechanics": INTERPRETER,
    "chat_progression": INTERPRETER,
    "narration": NARRATION,
}
_CHARS_PER_TOKEN = 4


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def extract_usage_tokens(usage: Any) -> dict[str, int]:
    """Normalizes provider usage (litellm) into prompt/completion/cached tokens."""
    if usage is None:
        return {}
    prompt_tokens = _int_or_none(getattr(usage, "prompt_tokens", None))
    completion_tokens = _int_or_none(getattr(usage, "completion_tokens", None))
    if prompt_tokens is None or completion_tokens is None:
        return {}
    details = getattr(usage, "prompt_tokens_details", None)
    cached = _int_or_none(getattr(details, "cached_tokens", None)) or _int_or_none(
        getattr(usage, "cache_read_input_tokens", None)
    )
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cached_prompt_tokens": cached or 0,
    }


def _content_chars(content: Any) -> int:
    """Characters of a message content: plain text or cache-marked text blocks."""
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(str(b.get("text") or "")) for b in content if isinstance(b, dict))
    return 0


def _estimate_tokens(chars: int) -> int:
    return math.ceil(chars / _CHARS_PER_TOKEN)


@dataclass
class UsageTotals:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0

    def add(self, tokens: dict[str, int]) -> None:
        self.calls += 1
        self.input_tokens += tokens["prompt_tokens"]
        self.output_tokens += tokens["completion_tokens"]
        self.cached_tokens += tokens["cached_prompt_tokens"]

    def as_dict(self) -> dict[str, int]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cached_tokens": self.cached_tokens,
        }


@dataclass
class TurnUsage:
    """Collects the calls of one turn, grouped into interpreter, narration and other."""

    total: UsageTotals = field(default_factory=UsageTotals)
    groups: dict[str, UsageTotals] = field(default_factory=dict)
    estimated: bool = False

    def record(self, usage: Any, messages: Any, answer: str, phase: str | None) -> None:
        """Adds one call; without provider usage the tokens are estimated from the text."""
        tokens = extract_usage_tokens(usage)
        if not tokens:
            self.estimated = True
            prompt_chars = sum(_content_chars(m.get("content")) for m in messages or [])
            tokens = {
                "prompt_tokens": _estimate_tokens(prompt_chars),
                "completion_tokens": _estimate_tokens(len(answer)),
                "cached_prompt_tokens": 0,
            }
        group = _GROUP_BY_PHASE.get(phase or "", OTHER)
        self.total.add(tokens)
        self.groups.setdefault(group, UsageTotals()).add(tokens)

    def as_dict(self) -> dict[str, Any]:
        return {
            **self.total.as_dict(),
            "interpreted": INTERPRETER in self.groups,
            "estimated": self.estimated,
            "groups": {name: totals.as_dict() for name, totals in self.groups.items()},
        }


_TURN_USAGE: ContextVar[TurnUsage | None] = ContextVar("llm_turn_usage", default=None)


def start_turn_usage() -> TurnUsage:
    """Binds a fresh collector to the current request/task and returns it."""
    usage = TurnUsage()
    _TURN_USAGE.set(usage)
    return usage


def record_response(response: Any, messages: Any, phase: str | None) -> None:
    """Records a complete (non-streamed) response into the running turn, if there is one."""
    turn = _TURN_USAGE.get()
    if turn is None:
        return
    choices = getattr(response, "choices", None) or [None]
    content = getattr(getattr(choices[0], "message", None), "content", None)
    answer = content if isinstance(content, str) else ""
    turn.record(getattr(response, "usage", None), messages, answer, phase)


async def record_stream(stream: Any, messages: Any, phase: str | None) -> AsyncGenerator[Any]:
    """Passes a stream through and records its usage when it ends, also when it is cut off."""
    turn = _TURN_USAGE.get()
    usage: Any = None
    parts: list[str] = []
    try:
        async for chunk in stream:
            usage = getattr(chunk, "usage", None) or usage
            choices = getattr(chunk, "choices", None)
            text = getattr(getattr(choices[0], "delta", None), "content", None) if choices else None
            if isinstance(text, str):
                parts.append(text)
            yield chunk
    finally:
        if turn is not None:
            turn.record(usage, messages, "".join(parts), phase)
