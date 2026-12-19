"""One-line opponent banter for Talewyrd duels (small LLM with deterministic fallbacks)."""

from __future__ import annotations

import logging
import random
from typing import Any, Optional

from backend.core.llm_router import GameMasterLLM

logger = logging.getLogger(__name__)

MAX_BANTER_CHARS = 160

BANTER_SYSTEM_PROMPT = (
    "You write a single short line of playful, in-character tabletop card-game banter. "
    "Speak directly to the player from the opponent's perspective. Never mention hidden cards, "
    "game mechanics, numbers, or rules. At most 18 words, no quotation marks, no stage directions."
)

FALLBACK_LINES: dict[str, tuple[str, ...]] = {
    "opening": (
        "Shuffle well. Fate loves a bold opening hand.",
        "Sit down and roll. Let us see whose luck holds tonight.",
        "I have been waiting for a worthy duel. Show me your best.",
    ),
    "winning": (
        "The dice lean my way, friend. Care to turn the tide?",
        "Your paths are thinning. Time to think two steps ahead.",
        "Steady now—this match is slipping from your grasp.",
    ),
    "losing": (
        "A clever play! I will remember that one.",
        "You have sharp instincts. I am not done yet, though.",
        "Well struck. Let us see if my next roll answers back.",
    ),
    "even": (
        "Close match so far. Every single die matters now.",
        "Good rhythm! This board could swing either way.",
        "Neither of us is blinking first. Your move.",
    ),
    "win": (
        "A fine match! Victory favors patience and a kind die.",
        "Well played. Next time, perhaps fate will smile on you.",
    ),
    "loss": (
        "Nicely done! You earned that victory cleanly.",
        "Well played. I demand a rematch soon.",
    ),
    "reply": (
        "Bold talk. Let your dice back it up!",
        "Hah! We will see when the next round lands.",
        "Keep talking—I like a lively table.",
    ),
}


def clean_banter_line(raw: str) -> str:
    """Normalize whitespace and surrounding quotes, trimming to MAX_BANTER_CHARS."""
    line = " ".join((raw or "").split()).strip().strip("\"'“”„«»")
    if len(line) <= MAX_BANTER_CHARS:
        return line
    return line[: MAX_BANTER_CHARS - 1].rstrip() + "…"


def character_persona_summary(sheet: dict[str, Any]) -> str:
    """Extract a compact persona summary from a UserCharacter sheet."""
    parts: list[str] = []
    for key in ("name", "role", "personality", "description", "goal", "backstory"):
        value = str(sheet.get(key) or "").strip()
        if value and value not in parts:
            parts.append(value)
    return " ".join(parts)[:500]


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


def _small_llm(user: Any) -> tuple[GameMasterLLM, str] | None:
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
    seed: Optional[int] = None,
) -> str:
    """Return one in-character opponent line using the small model or a fallback line."""
    fallback_pool = FALLBACK_LINES.get(mood, FALLBACK_LINES["even"])
    rng = random.Random(seed) if seed is not None else random.Random()
    fallback = rng.choice(fallback_pool)

    llm_info = _small_llm(user)
    if llm_info is None:
        return fallback
    llm, model = llm_info
    persona = character_persona_summary(sheet) or "Friendly tabletop rival"
    name = str(sheet.get("name") or "Opponent")
    events_text = "\n- ".join(e for e in recent_events[-4:] if e) or "The duel is underway."
    if player_remark:
        user_prompt = (
            f"Opponent: {name}. Persona: {persona}.\n"
            f"Mood: {mood}.\n"
            f"The player says: {player_remark[:240]}\n"
            f"Recent public events:\n- {events_text}\n"
            "Write a short reply in character."
        )
    else:
        user_prompt = (
            f"Opponent: {name}. Persona: {persona}.\n"
            f"Mood: {mood}.\n"
            f"Recent public events:\n- {events_text}\n"
            "Write one short remark fitting the mood."
        )
    try:
        raw = await llm.aexecute_simple_task(
            BANTER_SYSTEM_PROMPT,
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
