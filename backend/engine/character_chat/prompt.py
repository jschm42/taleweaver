"""Prompt construction for Character Chat (cache-friendly prefix order)."""

from __future__ import annotations

from typing import Any, Optional

from backend.core.content_rating import age_rating_prompt_block
from backend.engine.characters.persona import character_persona_summary

RECENT_MESSAGES_LIMIT = 20
DEFAULT_PLAYER_NAME = "Gamer"


def _cast_block(members: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for member in members:
        key = member["key"]
        name = member["name"]
        persona = str(member.get("persona") or "").strip() or f"Name: {name}"
        blocks.append(f"[@{key}] {name}\n{persona}")
    return "\n\n".join(blocks)


def _player_block(player_character: Optional[dict[str, Any]]) -> str:
    if not player_character:
        return (
            f'The user is speaking as themself. Address and know them as "{DEFAULT_PLAYER_NAME}", '
            "never by any account username."
        )
    name = str(player_character.get("name") or DEFAULT_PLAYER_NAME).strip() or DEFAULT_PLAYER_NAME
    persona = character_persona_summary(player_character)
    return (
        f'The user is roleplaying as their character "{name}". You know them as {name}:\n{persona}'
    )


def build_chat_system_prompt(
    members: list[dict[str, Any]],
    *,
    situation: str = "",
    max_age_rating: Optional[int] = None,
    player_character: Optional[dict[str, Any]] = None,
) -> str:
    """Build the static system prompt (rules, cast profiles, situation, age rating)."""
    is_group = len(members) > 1
    if is_group:
        turn_rule = (
            "In this group chat, 1 to 3 characters answer per turn. "
            "Any character addressed by name must answer. "
            "Characters may react to each other naturally."
        )
    else:
        turn_rule = "You are the only character in this chat; always answer."

    lines = [
        "You are roleplaying the character(s) below in a direct conversation.",
        "There is no Game Master, no narration, no dice, no inventory, and no adventure.",
        turn_rule,
        "Reply ONLY with spoken dialogue and brief, natural gestures in character.",
        "Never write narrative paragraphs, scene prose, or lines/actions for the user.",
        "Write in the same language the user writes in (or match the cast bio if no user message is given).",
        "Prefix every character reply with their exact tag on a new line, e.g. `@c1: ...`.",
        "",
        _player_block(player_character),
    ]

    rating_block = age_rating_prompt_block(max_age_rating)
    if rating_block:
        lines.extend(["", rating_block])

    cleaned_situation = situation.strip()
    if cleaned_situation:
        lines.extend(["", f"Current situation: {cleaned_situation}"])

    lines.extend(["", "## Cast", _cast_block(members)])
    return "\n".join(lines)


def _format_history_messages(
    history: list[dict[str, Any]],
    members: list[dict[str, Any]],
) -> list[dict[str, str]]:
    key_by_char_id = {str(m["character_id"]): str(m["key"]) for m in members}
    key_by_name = {str(m["name"]).lower(): str(m["key"]) for m in members}
    formatted: list[dict[str, str]] = []
    for msg in history[-RECENT_MESSAGES_LIMIT:]:
        sender = msg.get("sender")
        text = str(msg.get("text") or "").strip()
        if not text:
            continue
        if sender == "user":
            speaker_name = str(msg.get("speaker_name") or DEFAULT_PLAYER_NAME)
            formatted.append({"role": "user", "content": f"{speaker_name}: {text}"})
            continue
        speaker_id = str(msg.get("speaker_id") or "")
        speaker_name = str(msg.get("speaker_name") or "")
        key = (
            key_by_char_id.get(speaker_id)
            or key_by_name.get(speaker_name.lower())
            or members[0]["key"]
        )
        formatted.append({"role": "assistant", "content": f"@{key}: {text}"})
    return formatted


def build_chat_messages(
    members: list[dict[str, Any]],
    history: list[dict[str, Any]],
    *,
    situation: str = "",
    summary: str = "",
    max_age_rating: Optional[int] = None,
    player_character: Optional[dict[str, Any]] = None,
    continue_group: bool = False,
) -> list[dict[str, str]]:
    """Build the ordered message list for ``GameMasterLLM.stream_simple_task``."""
    system_prompt = build_chat_system_prompt(
        members,
        situation=situation,
        max_age_rating=max_age_rating,
        player_character=player_character,
    )
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]

    cleaned_summary = summary.strip()
    if cleaned_summary:
        messages.append(
            {
                "role": "system",
                "content": f"Earlier conversation summary:\n{cleaned_summary}",
            }
        )

    messages.extend(_format_history_messages(history, members))

    if continue_group:
        messages.append(
            {
                "role": "user",
                "content": (
                    "[Continue the group conversation for one short round among yourselves "
                    "(1 to 3 characters). Remember to prefix each reply with @c1:, @c2:, etc.]"
                ),
            }
        )
    return messages
