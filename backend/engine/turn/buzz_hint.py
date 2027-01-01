"""Buzz's hints: the Game Master model turns the current chapter's walkthrough into a hint.

The XP is only charged once the hint exists. A detailed hint also unlocks the chapter's
walkthrough for the Play-Agent and grants the negative "Spoiler Seeker" award.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.core.awards import SPOILER_SEEKER_AWARD
from backend.core.content_rules import adventure_content_rules
from backend.core.hint_prompts import (
    BUZZ_HINT_SYSTEM_PROMPT,
    BUZZ_HINT_USER_PROMPT,
    HINT_LANGUAGE_FIXED,
    HINT_LANGUAGE_FROM_STORY,
    HINT_LEVEL_RULES,
)
from backend.core.llm_router import GameMasterLLM
from backend.engine.rules.hints import HINT_COSTS, HintLevel, add_hint, chapter_hints
from backend.engine.rules.walkthrough_unlocks import mark_revealed, walkthrough_status
from backend.engine.turn.gm_context import chapter_scoped
from backend.engine.turn.turn_context_helpers import resolve_model_settings
from backend.engine.turn.turn_transaction import release_turn_lock, reload_after_wait
from backend.models.chat import ChatMessage

_HISTORY_MESSAGES = 12
_HISTORY_MESSAGE_CHARS = 700
# A paragraph that is only a stage direction ("*Buzz strums a chord.*"); models add one at times.
_STAGE_DIRECTION = re.compile(r"^[ \t]*\*(?!\*)[^*\n]+\*[ \t]*$", re.MULTILINE)


class HintUnavailableError(Exception):
    """The current chapter has no walkthrough Buzz could draw on."""


class HintGenerationError(Exception):
    """The model gave no usable hint; nothing was charged."""


def spoken_hint(text: str) -> str:
    """The hint as Buzz says it: no stage-direction paragraphs, no quotes around the text."""
    spoken = _STAGE_DIRECTION.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", spoken).strip().strip('"“”„').strip()


def hint_offer(adventure: Any, state: Any, current_xp: int) -> dict[str, Any]:
    """What Buzz can offer right now (``GET /{game_id}/hint``)."""
    current = walkthrough_status(adventure, state)["current"]
    hints = chapter_hints(state, current["sequence_id"]) if current else []
    return {
        "available": current is not None,
        "costs": dict(HINT_COSTS),
        "current_xp": current_xp,
        "last_hint": hints[-1] if hints else None,
    }


async def _recent_story(manager: Any) -> str:
    rows = await manager.db.execute(
        select(ChatMessage.role, ChatMessage.content)
        .where(
            ChatMessage.session_id == manager.state.session_id,
            ChatMessage.role.in_(("user", "assistant")),
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(_HISTORY_MESSAGES)
    )
    labels = {"user": "PLAYER", "assistant": "GAME MASTER"}
    lines = [
        f"{labels[role]}: {' '.join(str(content or '').split())[:_HISTORY_MESSAGE_CHARS]}"
        for role, content in rows.all()
    ]
    return "\n".join(reversed(lines)) or "(the adventure just started)"


def _quest_lines(manager: Any) -> str:
    quests = chapter_scoped(manager.state.quests or [], manager.adventure, manager.state)
    lines = [
        f"- {q.get('title') or q.get('id')}: {q.get('status') or 'open'}"
        for q in quests
        if isinstance(q, dict)
    ]
    return "\n".join(lines) or "(none)"


async def _user_prompt(manager: Any, chapter: dict[str, Any]) -> str:
    scene = await manager.suggestions.build_player_only_suggestion_context()
    earlier = chapter_hints(manager.state, chapter["sequence_id"])

    def names(key: str) -> str:
        return ", ".join(scene[key]) or "(none)"

    return BUZZ_HINT_USER_PROMPT.format(
        chapter=chapter["name"],
        walkthrough=chapter["content"],
        place=f"{scene['scene_label']}: {scene['scene_description']}",
        npcs=names("visible_npcs"),
        objects=names("visible_objects"),
        exits=names("unlocked_exits"),
        items=names("inventory_items"),
        quests=_quest_lines(manager),
        history=await _recent_story(manager),
        earlier=json.dumps([h.get("text") for h in earlier], ensure_ascii=False)
        if earlier
        else "(none)",
    )


async def _ask_game_master(
    manager: Any, chapter: dict[str, Any], level: HintLevel, language: str | None
) -> str:
    system_prompt = BUZZ_HINT_SYSTEM_PROMPT.format(
        level_rule=HINT_LEVEL_RULES[level],
        language_rule=HINT_LANGUAGE_FIXED.format(language=language)
        if language
        else HINT_LANGUAGE_FROM_STORY,
    ) + adventure_content_rules(manager.adventure)
    user_prompt = await _user_prompt(manager, chapter)
    models = resolve_model_settings(manager.user.llm_settings or {})
    try:
        llm = GameMasterLLM(
            manager.user, provider=models["complex_model_provider"], model_category="complex"
        )
        await release_turn_lock(manager)
        text = await llm.aexecute_simple_task(
            system_prompt,
            user_prompt,
            models["complex_model"],
            adventure_id=manager.state.template_id,
            game_id=manager.state.session_id,
            operation="buzz_hint",
            phase="hint",
            metadata={"level": level},
        )
    except Exception as exc:
        raise HintGenerationError("The hint could not be generated.") from exc
    cleaned = spoken_hint(str(text or ""))
    if not cleaned:
        raise HintGenerationError("The model returned an empty hint.")
    return cleaned


async def _grant_spoiler_award(manager: Any) -> None:
    adventure, session_id = manager.adventure, manager.state.session_id
    earned = list(manager.user.earned_awards or [])
    if any(
        award.get("key") == SPOILER_SEEKER_AWARD["key"]
        and (award.get("adventure_id") == adventure.id or award.get("session_id") == session_id)
        for award in earned
    ):
        return
    entry = {
        **SPOILER_SEEKER_AWARD,
        "template_id": adventure.id,
        "adventure_id": adventure.id,
        "adventure_title": adventure.title,
        "session_id": session_id,
        "earned_at": datetime.now(UTC).isoformat(),
    }
    manager.user.earned_awards = [*earned, entry]
    flag_modified(manager.user, "earned_awards")
    await manager._save_chat_message(
        "system", f"Negative award received: {SPOILER_SEEKER_AWARD['title']}"
    )


async def buy_hint(manager: Any, level: HintLevel, language: str | None = None) -> dict[str, Any]:
    """Generates the hint, charges its XP and commits; returns hint, cost and the new XP."""
    chapter = walkthrough_status(manager.adventure, manager.state)["current"]
    if chapter is None:
        raise HintUnavailableError("There is no walkthrough for the current chapter.")

    text = await _ask_game_master(manager, chapter, level, language)

    await reload_after_wait(manager)
    cost = HINT_COSTS[level]
    manager.avatar.exp = (manager.avatar.exp or 0) - cost
    add_hint(manager.state, chapter["sequence_id"], level, text)
    if level == "detailed":
        mark_revealed(manager.state, chapter["sequence_id"])
        await _grant_spoiler_award(manager)
    await manager.db.commit()
    return {"hint": text, "level": level, "cost": cost, "current_xp": manager.avatar.exp}
