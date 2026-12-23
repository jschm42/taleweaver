"""One-line opponent banter for Talewyrd duels (small LLM with deterministic fallbacks)."""

from __future__ import annotations

import logging
import random
import re
from typing import Any, Optional

from backend.core.llm_router import GameMasterLLM
from backend.core.prompts import get_vocal_direction_prompt
from backend.engine.audio.tts_slots import DIALOGUE_SLOT, slot_profile

logger = logging.getLogger(__name__)

MAX_BANTER_CHARS = 220
MAX_PERSONA_CHARS = 1600

_ANGLE_TAG_RE = re.compile(r"<\s*([A-Za-z][A-Za-z ,'-]{0,38}?)\s*>")
_LEADING_TAGS_RE = re.compile(r"^((?:\[[a-z][a-z ,'-]{0,38}\]\s*)+)")

_PERSONA_FIELDS: tuple[tuple[str, str], ...] = (
    ("name", "Name"),
    ("role", "Role"),
    ("teaser", "Summary"),
    ("character", "Character & Voice"),
    ("personality", "Personality"),
    ("description", "Description"),
    ("backstory", "Backstory"),
    ("goal", "Goal"),
    ("appearance", "Appearance"),
)

BANTER_SYSTEM_PROMPT = (
    "You write a single short spoken remark for a tabletop card-and-dice duel. "
    "Speak directly to the player in character, exactly as this character would in an adventure: "
    "preserve their bio, tone, vocabulary, quirks, attitude, and worldview while reacting to the duel. "
    "Never mention hidden cards, game mechanics, numbers, or rules. "
    "At most 22 words, no quotation marks, no narrative prose, and no stage directions in parentheses. "
    "Write dialogue in the language of the player's remark if given, otherwise match the language "
    "of the character bio. Audio tags in square brackets must always be lowercase English."
)

FALLBACK_LINES: dict[str, tuple[str, ...]] = {
    "opening": (
        "[playful] Shuffle well. Fate loves a bold opening hand.",
        "[amused] Sit down and roll. Let us see whose luck holds tonight.",
        "[cheerful] I have been waiting for a worthy duel. Show me your best.",
    ),
    "winning": (
        "[mischievously] The dice lean my way, friend. Care to turn the tide?",
        "[amused] Your paths are thinning. Time to think two steps ahead.",
        "[calm] Steady now, this match is slipping from your grasp.",
    ),
    "losing": (
        "[surprised] A clever play! I will remember that one.",
        "[thoughtful] You have sharp instincts. I am not done yet, though.",
        "[amused] Well struck. Let us see if my next roll answers back.",
    ),
    "even": (
        "[tense] Close match so far. Every single die matters now.",
        "[cheerful] Good rhythm! This board could swing either way.",
        "[playful] Neither of us is blinking first. Your move.",
    ),
    "win": (
        "[warmly] A fine match! Victory favors patience and a kind die.",
        "[amused] Well played. Next time, perhaps fate will smile on you.",
    ),
    "loss": (
        "[warmly] Nicely done! You earned that victory cleanly.",
        "[playful] Well played. I demand a rematch soon.",
    ),
    "reply": (
        "[mischievously] Bold talk. Let your dice back it up!",
        "[laughs] We will see when the next round lands.",
        "[amused] Keep talking, I like a lively table.",
    ),
}


def _strip_wrapping_quotes(text: str) -> str:
    return text.strip().strip("\"'“”„«»").strip()


def clean_banter_line(raw: str) -> str:
    """Normalize whitespace, bracket tags, and outer quotes while preserving [emotion] tags."""
    line = " ".join((raw or "").split()).strip()
    line = _ANGLE_TAG_RE.sub(lambda m: f"[{m.group(1).strip().lower()}]", line)
    lead_match = _LEADING_TAGS_RE.match(line)
    if lead_match:
        tags = lead_match.group(1).strip()
        rest = _strip_wrapping_quotes(line[lead_match.end() :])
        line = f"{tags} {rest}".strip() if rest else tags
    else:
        line = _strip_wrapping_quotes(line)
    if len(line) <= MAX_BANTER_CHARS:
        return line
    return line[: MAX_BANTER_CHARS - 1].rstrip() + "…"


def character_persona_summary(sheet: dict[str, Any]) -> str:
    """Build a structured persona profile from a UserCharacter sheet."""
    parts: list[str] = []
    for key, label in _PERSONA_FIELDS:
        value = " ".join(str(sheet.get(key) or "").split()).strip()
        if value:
            parts.append(f"{label}: {value}")
    raw_tags = sheet.get("tags")
    if isinstance(raw_tags, list):
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
        if tags:
            parts.append(f"Tags: {', '.join(tags)}")
    return "\n".join(parts)[:MAX_PERSONA_CHARS]


def vocal_direction(user: Any) -> str:
    """How to write audio tags for the speech provider in use (duel remarks are dialogue)."""
    tts_settings = getattr(user, "tts_settings", None) or {}
    profile = slot_profile(tts_settings, DIALOGUE_SLOT)
    provider = str(profile.get("provider") or "google").lower()
    if provider == "browser":
        provider = "google"
    return get_vocal_direction_prompt(provider)


def duel_mood(player_vitality: int, opponent_vitality: int, winner: Optional[str] = None) -> str:
    """Determine opponent mood from public vitality values or final winner."""
    if winner == "opponent":
        return "win"
    if winner == "player":
        return "loss"
    diff = opponent_vitality - player_vitality
    if diff >= 3:
        return "winning"
    if diff <= -3:
        return "losing"
    return "even"


def small_banter_llm(user: Any) -> tuple[GameMasterLLM, str] | None:
    llm_settings = getattr(user, "llm_settings", None) or {}
    provider = (
        llm_settings.get("small_model_provider")
        or llm_settings.get("preferred_provider")
        or "openai"
    )
    model = llm_settings.get("small_model") or ""
    if not model:
        return None
    encrypted_keys = getattr(user, "encrypted_api_keys", None) or {}
    if provider not in ("ollama", "custom_openai") and not encrypted_keys.get(provider):
        return None
    try:
        llm = GameMasterLLM(user=user, provider=provider, model_category="small")
    except Exception:
        return None
    return llm, model


async def generate_opponent_line(
    user: Any,
    sheet: dict[str, Any],
    mood: str,
    recent_events: list[str],
    *,
    player_remark: Optional[str] = None,
    player_name: Optional[str] = None,
    seed: Optional[int] = None,
) -> str:
    """Return one in-character opponent line using the small model or a fallback line."""
    fallback_pool = FALLBACK_LINES.get(mood, FALLBACK_LINES["even"])
    rng = random.Random(seed) if seed is not None else random.Random()
    fallback = rng.choice(fallback_pool)

    llm_info = small_banter_llm(user)
    if llm_info is None:
        return fallback
    llm, model = llm_info
    persona = character_persona_summary(sheet) or "Friendly tabletop rival"
    name = str(sheet.get("name") or "Opponent")
    events_text = "\n- ".join(e for e in recent_events[-4:] if e) or "The duel is underway."
    player_line = f"Opponent across the table (player): {player_name}\n" if player_name else ""
    if player_remark:
        user_prompt = (
            f"Speak as {name}.\n{persona}\n"
            f"{player_line}Current mood: {mood}.\n"
            f"The player says: {player_remark[:240]}\n"
            f"Recent public events:\n- {events_text}\n"
            "Write one short in-character reply with an appropriate leading [audio tag]."
        )
    else:
        user_prompt = (
            f"Speak as {name}.\n{persona}\n"
            f"{player_line}Current mood: {mood}.\n"
            f"Recent public events:\n- {events_text}\n"
            "Write one short in-character remark with an appropriate leading [audio tag]."
        )
    try:
        raw = await llm.aexecute_simple_task(
            f"{BANTER_SYSTEM_PROMPT}\n\n{vocal_direction(user)}",
            user_prompt,
            model,
            operation="talewyrd.banter",
            phase="narration",
        )
    except Exception as exc:
        logger.warning("Talewyrd banter LLM call failed: %s", exc)
        return fallback
    cleaned = clean_banter_line(raw) if isinstance(raw, str) else ""
    return cleaned or fallback
