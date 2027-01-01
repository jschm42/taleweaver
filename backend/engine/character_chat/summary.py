"""Rolling summary for Character Chat using the small LLM."""

from __future__ import annotations

import logging
from typing import Any

from backend.core.llm_router import GameMasterLLM

logger = logging.getLogger(__name__)

SUMMARY_THRESHOLD = 24
KEEP_RECENT_COUNT = 16
MAX_SUMMARY_CHARS = 1500

_SUMMARY_SYSTEM_PROMPT = (
    "You maintain a concise, factual summary of an ongoing in-character conversation. "
    "Preserve key topics, promises, emotional shifts, and relationship dynamics. "
    "Write in plain third-person prose, at most 180 words."
)


def _format_transcript(messages: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for msg in messages:
        name = str(msg.get("speaker_name") or "Speaker")
        text = " ".join(str(msg.get("text") or "").split())
        if text:
            lines.append(f"{name}: {text}")
    return "\n".join(lines)


async def summarize_older_messages(
    user: Any,
    previous_summary: str,
    older_messages: list[dict[str, Any]],
) -> str | None:
    """Return an updated summary for ``older_messages``, or ``None`` if unavailable/failed."""
    if not older_messages:
        return None
    llm_settings = getattr(user, "llm_settings", None) or {}
    provider = str(
        llm_settings.get("small_model_provider")
        or llm_settings.get("preferred_provider")
        or "openai"
    ).lower()
    model = str(llm_settings.get("small_model") or "").strip()
    if not model:
        return None

    transcript = _format_transcript(older_messages)
    if not transcript:
        return None

    prev_block = (
        f"Previous summary:\n{previous_summary.strip()}\n\n" if previous_summary.strip() else ""
    )
    user_prompt = (
        f"{prev_block}New messages to fold into the summary:\n{transcript}\n\n"
        "Write the updated summary:"
    )

    try:
        llm = GameMasterLLM(user=user, provider=provider, model_category="small")
        result = await llm.aexecute_simple_task(
            system_prompt=_SUMMARY_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            model=model,
            operation="character_chat_summary",
            phase="summary",
        )
    except Exception:
        logger.warning("Character chat rolling summary failed", exc_info=True)
        return None

    cleaned = " ".join(str(result or "").split()).strip()
    if not cleaned:
        return None
    return cleaned[:MAX_SUMMARY_CHARS]
