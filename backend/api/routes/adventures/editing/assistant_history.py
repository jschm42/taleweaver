"""Keeps the assistant's conversation short: old messages become a summary."""

import logging

from backend.api.routes.adventures.templates import _small_model_choice
from backend.core.assistant_prompts import HISTORY_SUMMARY_SYSTEM_PROMPT
from backend.core.llm_router import GameMasterLLM
from backend.models.user import User
from backend.schemas.assistant import ASSISTANT_SUMMARY_MAX, AssistantMessage

logger = logging.getLogger(__name__)

# Above one of these limits the older part is summarized; the newest messages always stay as they are.
HISTORY_CHAR_LIMIT = 12000
HISTORY_MESSAGE_LIMIT = 24
KEEP_RECENT_MESSAGES = 6
_SPEAKERS = {"user": "Author", "assistant": "Assistant"}


def format_messages(messages: list[AssistantMessage]) -> str:
    return "\n\n".join(f"{_SPEAKERS[m.role]}: {m.text.strip()}" for m in messages)


def messages_to_summarize(history: list[AssistantMessage]) -> int:
    """How many of the oldest messages should be replaced by a summary."""
    too_long = sum(len(m.text) for m in history) > HISTORY_CHAR_LIMIT
    if not too_long and len(history) <= HISTORY_MESSAGE_LIMIT:
        return 0
    return max(len(history) - KEEP_RECENT_MESSAGES, 0)


async def shorten_history(
    user: User, history: list[AssistantMessage], summary: str
) -> tuple[str, int]:
    """Summary text and the number of messages it covers; unchanged when the model fails."""
    count = messages_to_summarize(history)
    if count == 0:
        return summary, 0
    prompt = (
        f"SUMMARY SO FAR:\n{summary or '(none)'}\n\n"
        f"MESSAGES TO ADD:\n{format_messages(history[:count])}"
    )
    try:
        provider, model = _small_model_choice(user)
        gm = GameMasterLLM(user=user, provider=provider, model_category="small")
        text = await gm.aexecute_simple_task(
            system_prompt=HISTORY_SUMMARY_SYSTEM_PROMPT, user_prompt=prompt, model=model
        )
    except Exception as exc:
        logger.warning("Assistant history could not be summarized: %s", exc)
        return summary, 0
    cleaned = (text or "").strip()[:ASSISTANT_SUMMARY_MAX]
    return (cleaned, count) if cleaned else (summary, 0)
