"""Request timeouts of the LLM passes and the rule for repeating a request that timed out.

Each pass may set its own timeout (``<pass>_request_timeout``); empty uses the server defaults
(``INTELLIGENCE_TIMEOUT``, ``WORLDBUILDING_TIMEOUT``, ``STREAM_*_TIMEOUT``). OpenAI-compatible
endpoints have their own setting (``<pass>_custom_openai_timeout``, see ``custom_openai.py``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from backend.core.config import settings

LLM_PASSES = ("small", "complex", "generator", "play_agent", "compression")
MIN_REQUEST_TIMEOUT = 1
MAX_REQUEST_TIMEOUT = 3600
# Local models load and answer slowly, so Ollama never gets less than this by default.
OLLAMA_MIN_DEFAULT_TIMEOUT = 300


@dataclass(frozen=True)
class PassTimeouts:
    """Seconds to wait for a whole answer, for the first streamed token and between tokens."""

    request: int
    stream_initial: float
    stream_chunk: float


def default_request_timeout(category: str, provider: str) -> int:
    """The timeout of a pass whose setting is empty."""
    is_generator = category == "generator"
    default = int(settings.WORLDBUILDING_TIMEOUT if is_generator else settings.INTELLIGENCE_TIMEOUT)
    return max(default, OLLAMA_MIN_DEFAULT_TIMEOUT) if provider == "ollama" else default


def default_timeouts_payload() -> dict[str, dict[str, int]]:
    """Defaults per pass for the admin form: for Ollama and for all other providers."""
    return {
        kind: {category: default_request_timeout(category, kind) for category in LLM_PASSES}
        for kind in ("ollama", "default")
    }


def _own_timeout(llm_settings: dict[str, Any], category: str) -> int | None:
    try:
        value = int(llm_settings.get(f"{category}_request_timeout") or 0)
    except (TypeError, ValueError):
        return None
    return min(value, MAX_REQUEST_TIMEOUT) if value >= MIN_REQUEST_TIMEOUT else None


def resolve_pass_timeouts(
    llm_settings: dict[str, Any], category: str, provider: str
) -> PassTimeouts:
    """The pass's own timeout, which then also covers streaming, or the server defaults."""
    own = _own_timeout(llm_settings, category)
    request = own or default_request_timeout(category, provider)
    if own or provider == "ollama":
        return PassTimeouts(request, float(request), float(request))
    return PassTimeouts(
        request,
        float(settings.STREAM_INITIAL_TIMEOUT or 40.0),
        float(settings.STREAM_CHUNK_TIMEOUT or 12.0),
    )


def is_request_timeout(exc: BaseException) -> bool:
    """True when the server took longer than the configured request timeout to answer.

    LiteLLM reports read and connect timeouts alike, only the wrapped httpx error tells them apart.
    """
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        if isinstance(current, httpx.ReadTimeout):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def timeout_retry_limit(category: str, provider: str) -> int:
    """How often a request that timed out is sent again.

    A cloud provider sometimes hangs on a single request, so play gets a second try. World
    generation and local models are simply slow; a repetition would run into the same limit.
    """
    return 0 if category == "generator" or provider == "ollama" else 1


def play_agent_connection_settings(llm_settings: dict[str, Any]) -> dict[str, Any]:
    """Without an own or a shared endpoint URL the Play-Agent uses the one of pass 1."""
    if llm_settings.get("play_agent_custom_openai_url") or llm_settings.get("custom_openai_url"):
        return llm_settings
    url = llm_settings.get("small_custom_openai_url")
    return {**llm_settings, "play_agent_custom_openai_url": url}
