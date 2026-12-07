"""AI character sheets from a player's description (library characters and hero presets).

Two small-model tasks, both without storing anything (the forms take the result into their
draft for review):

* ``CharacterDraftSchema`` via ``build_character_prompt``: a full sheet from a description.
* ``build_idea_prompt``: a short character idea, or an improved version of the player's text.

Inside an adventure the author may let the adventure's setting shape the character
(``adventure_setting``); the adventure's language and known tags apply in any case.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from backend.engine.characters.sheet import TEXT_LIMITS, normalize_sheet
from backend.engine.world.section_context import clip

MAX_PROMPT_LENGTH = 2000
MAX_IDEA_LENGTH = 600
_PLOT_LIMIT = 2500


class CharacterDraftSchema(BaseModel):
    """What the model fills in; ids, portrait and talents stay with the form."""

    name: str = Field(..., description="The character's name.")
    role: str = Field(..., description="Class or narrative role, e.g. 'Cat burglar'.")
    teaser: str = Field(..., description="One catchy line for a selection card, max 160 chars.")
    description: str = Field(..., description="Backstory and look in 3-5 sentences.")
    goal: str = Field(..., description="Primary motivation, max 200 characters.")
    character: str = Field(..., description="Personality and quirks, max 200 characters.")
    appearance: str = Field(
        ...,
        description=(
            "Comma-separated ENGLISH visual keywords for the portrait (build, age, face, hair, "
            "clothing, gear), max 100 characters. No names."
        ),
    )
    tags: list[str] = Field(
        default=[], description="1-4 short lower-case tags, e.g. 'thief', 'elf', 'mage'."
    )
    strength: int = Field(..., description="1-20, 10 is average.")
    dexterity: int = Field(..., description="1-20, 10 is average.")
    intelligence: int = Field(..., description="1-20, 10 is average.")
    wisdom: int = Field(..., description="1-20, 10 is average.")
    charisma: int = Field(..., description="1-20, 10 is average.")
    armor_class: int = Field(..., description="8-18; light clothes 10, heavy armor 16.")
    hp: int = Field(..., description="Health, 60-120.")
    stamina: int = Field(..., description="Stamina, 60-100.")
    mana: int = Field(..., description="Mana, 0 for non-magic characters, up to 300.")

    model_config = {"extra": "forbid"}


CHARACTER_SYSTEM_PROMPT = (
    "You design player characters (heroes) for TaleWeaver, a text adventure engine. Turn the "
    "player's description into a complete, playable character sheet. Keep everything the "
    "player stated; invent the rest so it fits. Balance the stats: strengths in one or two "
    "attributes, weaknesses elsewhere, the six attributes together around 60-75.\n"
    "Write name, role, teaser, description, goal and personality in {language}; the appearance "
    "keywords are always English."
)

IDEA_SYSTEM_PROMPT = (
    "You help a player describe a hero for TaleWeaver, a text adventure engine. Respond with "
    "ONLY the description: 2-4 sentences in {language} about who the character is, where they "
    "come from, what they are good at and one flaw or secret. No heading, no list, no quotes."
)


def adventure_setting(adventure: Any) -> str:
    """The adventure as a short brief: title, tone, teaser, plot and rules."""
    tone = getattr(adventure, "selected_tone", None)
    tone_name = tone.get("name") or tone.get("id") if isinstance(tone, dict) else ""
    lines = [
        f"Title: {adventure.title}",
        f"Tone: {tone_name}" if tone_name else "",
        f"Teaser: {clip(adventure.teaser, 600)}" if (adventure.teaser or "").strip() else "",
        f"Plot: {clip(adventure.plot, _PLOT_LIMIT)}" if (adventure.plot or "").strip() else "",
        f"World rules: {clip(adventure.rules, 800)}"
        if (getattr(adventure, "rules", None) or "").strip()
        else "",
    ]
    return "\n".join(line for line in lines if line)


def player_setting(adventure: Any) -> str:
    """What a player may know of the adventure (title, tone, teaser): no plot, no rules."""
    tone = getattr(adventure, "selected_tone", None)
    tone_name = tone.get("name") or tone.get("id") if isinstance(tone, dict) else ""
    lines = [
        f"Title: {adventure.title}",
        f"Tone: {tone_name}" if tone_name else "",
        f"Teaser: {clip(adventure.teaser, 600)}" if (adventure.teaser or "").strip() else "",
    ]
    return "\n".join(line for line in lines if line)


def _language_line(language: Optional[str]) -> str:
    return language or "the language of the player's description (English if unclear)"


def character_system_prompt(language: Optional[str]) -> str:
    return CHARACTER_SYSTEM_PROMPT.format(language=_language_line(language))


def idea_system_prompt(language: Optional[str]) -> str:
    return IDEA_SYSTEM_PROMPT.format(language=_language_line(language))


def _context_blocks(setting: str, known_tags: list[str]) -> list[str]:
    blocks = []
    if setting:
        blocks.append(
            "ADVENTURE SETTING (the character must belong to this world, its era and its "
            f"story; give them a reason to be part of it):\n{setting}"
        )
    if known_tags:
        blocks.append(
            "TAGS THIS ADVENTURE REACTS TO (use the fitting ones before inventing new tags): "
            + ", ".join(known_tags)
        )
    return blocks


def build_character_prompt(
    description: str, name: str = "", setting: str = "", known_tags: Optional[list[str]] = None
) -> str:
    parts = [*_context_blocks(setting, known_tags or []), *_name_line(name)]
    text = clip(description, MAX_PROMPT_LENGTH) or "Surprise me with an original hero."
    parts.append(f"PLAYER'S DESCRIPTION:\n{text}")
    return "\n\n".join(parts)


def _name_line(name: str) -> list[str]:
    return [f"The character's name is {name.strip()}; keep it."] if name.strip() else []


def build_idea_prompt(
    current: str = "", setting: str = "", known_tags: Optional[list[str]] = None, name: str = ""
) -> str:
    parts = [*_context_blocks(setting, known_tags or []), *_name_line(name)]
    text = clip(current, MAX_PROMPT_LENGTH)
    if text:
        parts.append(
            "Improve and enrich this description; keep every idea it already has:\n" + text
        )
    else:
        parts.append("Invent an original, memorable hero.")
    return "\n\n".join(parts)


def clean_idea(text: str) -> str:
    cleaned = (text or "").strip().strip("`").strip().strip('"').strip()
    return cleaned[:MAX_IDEA_LENGTH]


def fit_text(text: str, limit: int) -> str:
    """``text`` within ``limit`` characters, cut at a word boundary with an ellipsis."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}\u2026"


def draft_to_sheet(draft: CharacterDraftSchema) -> dict[str, Any]:
    """The draft as clean sheet fields (no id, portrait or talents; the form keeps its own).

    Models overshoot length limits; texts are cut at a word, not mid-word by the sheet clip.
    """
    raw = draft.model_dump()
    for key, limit in TEXT_LIMITS.items():
        if isinstance(raw.get(key), str):
            raw[key] = fit_text(raw[key], limit)
    sheet = normalize_sheet(raw, sheet_id="DRAFT") or {}
    keys = (*TEXT_LIMITS, "tags", "strength", "dexterity", "intelligence", "wisdom")
    keys += ("charisma", "armor_class", "hp", "stamina", "mana")
    return {key: sheet[key] for key in keys if key in sheet and key != "voice"}
