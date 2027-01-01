"""Character persona summary shared by Talewyrd duels and Character Chat."""

from __future__ import annotations

from typing import Any

MAX_PERSONA_CHARS = 1600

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
