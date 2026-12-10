"""The content rules every LLM text for the player follows: age rating plus the author's guidelines.

The age rating adds its fixed guidance (``content_rating.age_rating_prompt_block``); the author's
``content_guidelines`` add free-text rules on top (e.g. "no blood", "opponents flee instead of
dying"). Narration, combat text, banter, dynamic scenes, choice narration, the epilogue and
``tw.llm`` calls all append :func:`adventure_content_rules` to their system prompt.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.core.content_rating import age_rating_prompt_block

CONTENT_GUIDELINES_MAX_LENGTH = 1000

_GUIDELINES_HEADER = (
    "AUTHOR CONTENT GUIDELINES (binding for every text you write, stricter than the rating "
    "when they differ):"
)


def normalize_content_guidelines(value: Any) -> Optional[str]:
    """Return the trimmed guidelines text (at most 1000 characters), or ``None`` when empty."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:CONTENT_GUIDELINES_MAX_LENGTH].rstrip()


def content_rules_block(age_rating: Optional[int], content_guidelines: Any = None) -> str:
    """Return the rating guidance plus the author's guidelines, or ``''`` when neither is set."""
    block = age_rating_prompt_block(age_rating)
    guidelines = normalize_content_guidelines(content_guidelines)
    if guidelines:
        block += f"\n\n{_GUIDELINES_HEADER}\n{guidelines}"
    return block


def adventure_content_rules(adventure: Any) -> str:
    """Return :func:`content_rules_block` for an adventure (template or session copy)."""
    if adventure is None:
        return ""
    return content_rules_block(
        getattr(adventure, "age_rating", None),
        getattr(adventure, "content_guidelines", None),
    )


def manifest_content_guidelines(payload: dict[str, Any]) -> Optional[str]:
    """Read ``content_guidelines`` from ``payload['adventure']`` or the top level."""
    adv = payload.get("adventure") if isinstance(payload.get("adventure"), dict) else {}
    raw = adv.get("content_guidelines")
    if raw is None:
        raw = payload.get("content_guidelines")
    return normalize_content_guidelines(raw)
