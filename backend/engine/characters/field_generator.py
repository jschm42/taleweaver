"""AI help for a single field of a character form: writes an empty field, reworks a filled one.

The model sees the whole character as the form holds it, so the new text fits the rest.
Nothing is stored; the form takes the result into its draft.
"""

from __future__ import annotations

from typing import Any, Literal, get_args

from backend.engine.characters.sheet import TEXT_LIMITS, normalize_tags
from backend.engine.characters.sheet_generator import MAX_PROMPT_LENGTH, fit_text
from backend.engine.characters.sheet_parts import character_summary
from backend.engine.world.section_context import clip

CharacterField = Literal[
    "name", "role", "teaser", "description", "goal", "character", "appearance", "tags"
]
CHARACTER_FIELDS: tuple[str, ...] = get_args(CharacterField)
MAX_TAGS = 4

_FIELD_TASKS: dict[str, str] = {
    "name": "the character's NAME: just the name, no title or explanation",
    "role": "the ROLE: class or narrative role in 1-4 words, e.g. 'Cat burglar'",
    "teaser": "the TEASER: one catchy line for a selection card, max 160 characters",
    "description": "the DESCRIPTION: backstory and look in 3-5 sentences",
    "goal": "the GOAL: the primary motivation, max 200 characters",
    "character": "the PERSONALITY: traits and quirks, max 200 characters",
    "appearance": (
        "the APPEARANCE: comma-separated ENGLISH visual keywords for a portrait (build, age, "
        "face, hair, clothing, gear), max 300 characters, no names"
    ),
    "tags": f"the TAGS: 1-{MAX_TAGS} short lower-case tags, comma-separated, e.g. 'thief, elf'",
}
# The other texts of the form; name, role, tags and description are in ``character_summary``.
_EXTRA_LINES = {
    "teaser": "Teaser",
    "goal": "Goal",
    "character": "Personality",
    "appearance": "Appearance",
}

FIELD_SYSTEM_PROMPT = (
    "You help an author fill in the character sheet of a hero for TaleWeaver, a text adventure "
    "engine. Write exactly ONE field of the sheet so that it fits the rest of the character. "
    "Respond with ONLY the field's content in {language}: no label, no quotes, no alternatives. "
    "The appearance keywords are always English."
)


def field_system_prompt(language: str | None) -> str:
    return FIELD_SYSTEM_PROMPT.format(
        language=language or "the language of the character's texts (English if unclear)"
    )


def _current_value(sheet: dict[str, Any], field: str) -> str:
    value = sheet.get(field)
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value or "").strip()


def _character_lines(sheet: dict[str, Any], field: str) -> str:
    others = {key: value for key, value in sheet.items() if key != field}
    lines = [character_summary({**others, "tags": normalize_tags(others.get("tags"))})]
    lines += [
        f"{label}: {clip(_current_value(others, key), 400)}"
        for key, label in _EXTRA_LINES.items()
        if _current_value(others, key)
    ]
    return "\n".join(lines)


def build_field_prompt(
    field: str,
    sheet: dict[str, Any],
    wish: str = "",
    setting: str = "",
    known_tags: list[str] | None = None,
) -> str:
    """The user prompt for one field; ``wish`` is the author's description of the character."""
    parts = [f"ADVENTURE SETTING (the character belongs here):\n{setting}"] if setting else []
    parts.append(f"CHARACTER SO FAR:\n{_character_lines(sheet, field)}")
    if wish.strip():
        parts.append(f"AUTHOR'S DESCRIPTION:\n{clip(wish, MAX_PROMPT_LENGTH)}")
    if field == "tags" and known_tags:
        parts.append("PREFER FITTING TAGS THE ADVENTURE KNOWS: " + ", ".join(known_tags))
    parts.append(f"Write {_FIELD_TASKS[field]}.")
    current = clip(_current_value(sheet, field), 1000)
    if current:
        parts.append(
            "The field holds the text below. Write a better version; keep its facts, but do "
            f"not repeat it unchanged:\n{current}"
        )
    return "\n\n".join(parts)


def field_value(field: str, text: str) -> str | list[str]:
    """The model's answer as the field's value: tags as a clean list, texts within the limit."""
    cleaned = (text or "").strip().strip("`").strip().strip('"').strip()
    if field == "tags":
        return normalize_tags(cleaned.replace("\n", ",").split(","))[:MAX_TAGS]
    if field in {"name", "role", "teaser", "appearance"}:
        cleaned = " ".join(cleaned.split())
    return fit_text(cleaned, TEXT_LIMITS[field])
