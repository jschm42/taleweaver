"""Premise: the setting frame the Game Master gets instead of the plot.

The GM never receives the story text (``original_prompt``, informational only) or the whole
``plot`` (the author's arc with every later twist). It gets ``AdventureTemplate.premise``: world,
era, tone, the protagonist's starting situation and overall goal, with no revelations of later
chapters. Chapter secrets belong in the chapter's ``gm_brief`` (docs/specs/gm_context.md).

The World-Builder writes the premise. For imports of older files without one, the small model
drafts it once from the plot and the chapter titles (never from the story text); the editor can
draft it again on request. Adventures without a premise fall back to the plot.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import apply_global_settings
from backend.core.llm_router import GameMasterLLM
from backend.core.prompts import (
    PREMISE_GENERATION_SYSTEM_PROMPT,
    PREMISE_GENERATION_USER_PROMPT_TEMPLATE,
)
from backend.models.adventure_template import PREMISE_MAX_LENGTH

logger = logging.getLogger(__name__)

TOKEN_CHARS_RATIO = 4
PREMISE_TARGET_CHARS = 1200

_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*\n?|\n?```\s*$")
_LABEL_RE = re.compile(r"^(?:\*\*)?(?:premise)(?:\*\*)?\s*:\s*", re.IGNORECASE)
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


def clean_premise(text: str, max_chars: int = PREMISE_MAX_LENGTH) -> str:
    """Strips fences and an echoed label and cuts an over-long premise at a clean boundary."""
    cleaned = _FENCE_RE.sub("", (text or "").strip()).strip()
    cleaned = _LABEL_RE.sub("", cleaned, count=1).strip()
    if len(cleaned) > max_chars:
        cleaned = _cut_at_boundary(cleaned, max_chars)
    return cleaned.strip()


def chapter_outline(sequences: Any) -> str:
    """``- <title>`` lines of the chapters in order: the arc's shape without its secrets."""
    chapters = [s for s in sequences or [] if isinstance(s, dict)]
    chapters.sort(key=lambda seq: seq.get("order", 1))
    lines = [f"- {str(s.get('title') or s.get('id') or '').strip()}" for s in chapters]
    return "\n".join(line for line in lines if line != "- ") or "(none)"


async def generate_premise(
    user: Any,
    *,
    title: str,
    plot: str,
    sequences: Any = None,
    language: Optional[str] = None,
) -> str:
    """Asks the small model for a premise drawn from ``plot``; errors propagate."""
    if not (plot or "").strip():
        return ""
    provider, model = small_model_choice(user)
    gm = GameMasterLLM(user=user, provider=provider, model_category="small")
    result = await gm.aexecute_simple_task(
        system_prompt=PREMISE_GENERATION_SYSTEM_PROMPT.format(
            language=language or "English", max_chars=PREMISE_TARGET_CHARS
        ),
        user_prompt=PREMISE_GENERATION_USER_PROMPT_TEMPLATE.format(
            title=title or "Untitled adventure",
            plot=plot.strip(),
            chapters=chapter_outline(sequences),
        ),
        model=model,
    )
    return clean_premise(result or "")


async def store_generated_premise(db: AsyncSession, adventure: Any, user: Any) -> str:
    """Drafts and sets a missing premise from the plot; never raises and never commits."""
    if user is None or (adventure.premise or "").strip():
        return ""
    if not (adventure.plot or "").strip():
        return ""
    try:
        await apply_global_settings(db, user)
        premise = await generate_premise(
            user,
            title=adventure.title or "",
            plot=adventure.plot,
            sequences=adventure.sequences,
            language=adventure.language,
        )
    except Exception as exc:
        logger.warning("Premise generation failed for %s: %s", adventure.id, exc)
        return ""
    if premise:
        adventure.premise = premise
    return premise


def manifest_premise(adv_block: Any, manifest: Any) -> str:
    """The file's premise (adventure block first, then the manifest root), or ``""``."""
    for source in (adv_block, manifest):
        if isinstance(source, dict) and str(source.get("premise") or "").strip():
            return clean_premise(str(source["premise"]))
    return ""
