"""GM summary: the adventure's story text condensed for the Game Master's static prompt.

The full story text (``original_prompt``) can be tens of thousands of characters. The small
model condenses it once (on generation or import, or on request in the editor) into
``AdventureTemplate.gm_summary``. While ``use_gm_summary`` is on and a summary exists, the GM
prompt's WORLD CONTEXT carries the summary; otherwise the full text, as before.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import apply_global_settings
from backend.core.llm_router import GameMasterLLM
from backend.core.prompts import (
    GM_SUMMARY_GENERATION_SYSTEM_PROMPT,
    GM_SUMMARY_GENERATION_USER_PROMPT_TEMPLATE,
)

logger = logging.getLogger(__name__)

# About 500 tokens at the rough rate of four characters per token.
TOKEN_CHARS_RATIO = 4
GM_SUMMARY_TARGET_CHARS = 2000

_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*\n?|\n?```\s*$")
_LABEL_RE = re.compile(r"^(?:\*\*)?(?:gm\s+summary|summary)(?:\*\*)?\s*:\s*", re.IGNORECASE)
_BOUNDARIES = ("\n\n", "\n", ". ", "! ", "? ")


def estimate_tokens(text: str) -> int:
    """Rough token count (four characters per token); 0 for empty text."""
    stripped = (text or "").strip()
    if not stripped:
        return 0
    return max(1, len(stripped) // TOKEN_CHARS_RATIO)


def small_model_choice(user: Any) -> tuple[str, str]:
    """Provider and model of the user's small model, with the usual fallbacks."""
    llm_settings = getattr(user, "llm_settings", None) or {}
    provider = (
        llm_settings.get("small_model_provider")
        or llm_settings.get("complex_model_provider")
        or llm_settings.get("preferred_provider")
        or "openai"
    )
    return provider, llm_settings.get("small_model") or "gpt-4o-mini"


def _cut_at_boundary(text: str, max_chars: int) -> str:
    head = text[:max_chars]
    for boundary in _BOUNDARIES:
        cut = head.rfind(boundary)
        if cut >= max_chars // 2:
            return head[: cut + len(boundary)]
    return head


def clean_gm_summary(text: str, max_chars: int = GM_SUMMARY_TARGET_CHARS) -> str:
    """Strips fences and an echoed label and cuts an over-long summary at a clean boundary."""
    cleaned = _FENCE_RE.sub("", (text or "").strip()).strip()
    cleaned = _LABEL_RE.sub("", cleaned, count=1).strip()
    if len(cleaned) > max_chars:
        cleaned = _cut_at_boundary(cleaned, max_chars)
    return cleaned.strip()


async def generate_gm_summary(
    user: Any, *, title: str, original_prompt: str, language: Optional[str] = None
) -> str:
    """Asks the small model for a GM summary of ``original_prompt``; errors propagate."""
    if not (original_prompt or "").strip():
        return ""
    provider, model = small_model_choice(user)
    gm = GameMasterLLM(user=user, provider=provider, model_category="small")
    result = await gm.aexecute_simple_task(
        system_prompt=GM_SUMMARY_GENERATION_SYSTEM_PROMPT.format(language=language or "English"),
        user_prompt=GM_SUMMARY_GENERATION_USER_PROMPT_TEMPLATE.format(
            title=title or "Untitled adventure", original_prompt=original_prompt.strip()
        ),
        model=model,
    )
    return clean_gm_summary(result or "")


async def store_generated_gm_summary(db: AsyncSession, adventure: Any, user: Any) -> str:
    """Generates and sets a missing GM summary; never raises and never commits."""
    if user is None or not (adventure.original_prompt or "").strip():
        return ""
    if (adventure.gm_summary or "").strip():
        return ""
    try:
        await apply_global_settings(db, user)
        summary = await generate_gm_summary(
            user,
            title=adventure.title or "",
            original_prompt=adventure.original_prompt,
            language=adventure.language,
        )
    except Exception as exc:
        logger.warning("GM summary generation failed for %s: %s", adventure.id, exc)
        return ""
    if summary:
        adventure.gm_summary = summary
    return summary


def world_context_for_adventure(adventure: Any) -> str:
    """The WORLD CONTEXT of the GM prompt: the GM summary when enabled and present, else the
    full story text (also for older adventures that have no summary)."""
    summary = (getattr(adventure, "gm_summary", None) or "").strip()
    if bool(getattr(adventure, "use_gm_summary", True)) and summary:
        return summary
    return adventure.original_prompt or ""


def _explicit(adv_block: Any, manifest: Any, key: str) -> Any:
    for source in (adv_block, manifest):
        if isinstance(source, dict) and source.get(key) is not None:
            return source[key]
    return None


def manifest_use_gm_summary(adv_block: Any, manifest: Any) -> bool:
    """The file's ``use_gm_summary`` switch; on when neither block sets it."""
    value = _explicit(adv_block, manifest, "use_gm_summary")
    return True if value is None else bool(value)


def manifest_gm_summary(adv_block: Any, manifest: Any) -> str:
    """The file's stored GM summary, or ``""``."""
    return str(_explicit(adv_block, manifest, "gm_summary") or "").strip()
