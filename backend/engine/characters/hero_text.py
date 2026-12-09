"""``{hero}`` / ``{hero_role}`` placeholders in author texts, filled from the session hero.

Template data keeps the placeholders; the session start fills the texts it copies into the
session (plot, rules, end conditions, quests, intro) and the cut-scene payload fills passages
when it is built. Other ``{...}`` stay untouched.
"""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from typing import Any

_QUEST_TEXT_KEYS = ("title", "description", "goal", "impact")
HERO_STATE_KEY = "__hero__"


def hero_state(hero_id: str, avatar: Any, teaser: str = "") -> dict[str, str]:
    """``entity_states["__hero__"]``: the chosen hero, for texts filled after the start
    and the teaser the play view shows on the hero's hover card."""
    state = {
        "id": hero_id,
        "name": str(getattr(avatar, "name", None) or ""),
        "role": str(getattr(avatar, "role", None) or ""),
    }
    teaser = str(teaser or "").strip()
    if teaser:
        state["teaser"] = fill_hero(teaser, avatar)
    return state


def hero_teaser(entity_states: Any) -> str:
    """The chosen hero's teaser (empty for sessions started before it was stored)."""
    entry = (entity_states or {}).get(HERO_STATE_KEY) if isinstance(entity_states, dict) else None
    return str((entry or {}).get("teaser") or "") if isinstance(entry, dict) else ""


def hero_from_state(entity_states: Any) -> Any:
    entry = (entity_states or {}).get(HERO_STATE_KEY) if isinstance(entity_states, dict) else None
    entry = entry if isinstance(entry, dict) else {}
    return SimpleNamespace(name=entry.get("name") or "", role=entry.get("role") or "")


def fill_hero_cutscene(cutscene: Any, entity_states: Any) -> Any:
    """A client cut-scene payload with its passages filled (``None`` passes through)."""
    if not isinstance(cutscene, dict):
        return cutscene
    hero = hero_from_state(entity_states)
    filled = deepcopy(cutscene)
    filled["title"] = fill_hero(filled.get("title"), hero)
    for slide in filled.get("slides") or []:
        slide["passages"] = [fill_hero(text, hero) for text in slide.get("passages") or []]
    return filled


def hero_values(avatar: Any) -> dict[str, str]:
    return {
        "{hero}": str(getattr(avatar, "name", None) or "").strip(),
        "{hero_role}": str(getattr(avatar, "role", None) or "").strip(),
    }


def fill_hero(text: Any, avatar: Any) -> Any:
    """``text`` with the placeholders replaced; non-strings and empty values pass through."""
    if not isinstance(text, str) or "{hero" not in text:
        return text
    for placeholder, value in hero_values(avatar).items():
        if value:
            text = text.replace(placeholder, value)
    return text


def fill_hero_quests(quests: Any, avatar: Any) -> list[Any]:
    filled = deepcopy(quests) if isinstance(quests, list) else []
    for quest in (q for q in filled if isinstance(q, dict)):
        for key in _QUEST_TEXT_KEYS:
            if key in quest:
                quest[key] = fill_hero(quest[key], avatar)
    return filled
