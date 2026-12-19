"""Furnishing a scene: AI suggestions for its decorations and a few usable objects.

Decorations (``WorldScene.decorative_objects``) are short noun phrases the narration mentions;
the player cannot use them. Usable objects are real world objects the author may add as well.
The caller runs the prompt on the small model and stores nothing: the author picks first.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.content_rules import adventure_content_rules
from backend.engine.media.image_prompt_context import clean_appearance
from backend.engine.world.section_context import clip

MAX_DECORATIONS = 7
MAX_DECORATION_LENGTH = 100
MAX_USABLE_OBJECTS = 3
_MAX_DESCRIPTION = 400

FURNISH_SYSTEM_PROMPT = (
    "You furnish one scene (a room or place) of a text adventure. Suggest what plausibly stands, "
    "hangs or lies there, fitting the scene's description, the region and the setting.\n"
    "`decorations`: static background details the narration may mention but nobody can use. Short, "
    "concrete noun phrases of 2-5 words, lowercase except for words the language capitalizes, no "
    "punctuation at the end, e.g. 'dusty bookshelf', 'cobblestone floor'. No living beings, "
    "nothing to take or open.\n"
    "`objects`: furniture or basic items the player can use. CONTAINER for things that can be "
    "opened and hold items (wardrobe, chest), DEFAULT for everything else. `is_portable` is true "
    "only for things a person can carry. `description`: 1-2 sentences. `appearance`: "
    "comma-separated English visual keywords. Never invent keys, codes, weapons, quest items or "
    "clues.\n"
    "Never repeat or paraphrase anything that is already in the scene, and do not suggest the "
    "same thing as decoration and object.\n"
    "Write names, descriptions and decorations in {language}."
)


class UsableObject(BaseModel):
    """One usable object the author may add to the scene."""

    name: str = Field(..., description="Short name, max 60 characters.")
    description: str = Field(..., description="What it looks like and where it stands.")
    item_type: Literal["DEFAULT", "CONTAINER"]
    is_portable: bool
    appearance: str = Field(..., description="English visual keywords, max 300 characters.")


class SceneFurnishing(BaseModel):
    """What the model suggests for one scene."""

    decorations: list[str]
    objects: list[UsableObject]


def _bullets(heading: str, entries: Iterable[str]) -> str:
    lines = [f"- {entry}" for entry in entries] or ["- (none)"]
    return "\n".join([heading, *lines])


def free_decorations(scene: Any) -> int:
    """How many decorations the scene can still take."""
    return max(0, MAX_DECORATIONS - len(scene.decorative_objects or []))


def build_furnish_system_prompt(adventure: Any) -> str:
    prompt = FURNISH_SYSTEM_PROMPT.format(language=adventure.language or "English")
    return prompt + adventure_content_rules(adventure)


def build_furnish_prompt(
    adventure: Any,
    scene: Any,
    section: Optional[dict[str, Any]],
    object_names: list[str],
    *,
    include_objects: bool,
) -> str:
    """The user prompt; ``object_names`` are the objects already placed in the scene."""
    setting = adventure.premise or adventure.plot or adventure.teaser or ""
    present = [*(scene.decorative_objects or []), *object_names]
    objects = f"1 to {MAX_USABLE_OBJECTS} objects" if include_objects else "an empty `objects` list"
    parts = [f"ADVENTURE: {adventure.title}\n{clip(setting, 1500)}".rstrip()]
    if section:
        parts.append(f"REGION: {section['label']}\n{clip(section['description'], 500)}".rstrip())
    parts += [
        f"SCENE: {scene.label}\n{scene.description or ''}".rstrip(),
        _bullets("ALREADY IN THE SCENE:", present),
        f"Suggest exactly {free_decorations(scene)} new decorations and {objects}.",
    ]
    return "\n\n".join(parts)


def _clean_decorations(raw: list[str], taken: set[str], limit: int) -> list[str]:
    cleaned: list[str] = []
    for entry in raw:
        text = entry.strip().rstrip(",.;:!?")[:MAX_DECORATION_LENGTH].strip()
        if not text or text.casefold() in taken:
            continue
        taken.add(text.casefold())
        cleaned.append(text)
    return cleaned[:limit]


def _clean_objects(raw: list[UsableObject], taken: set[str]) -> list[UsableObject]:
    cleaned: list[UsableObject] = []
    for entry in raw:
        name = entry.name.strip()[:60]
        description = clip(entry.description, _MAX_DESCRIPTION)
        if not name or not description or name.casefold() in taken:
            continue
        taken.add(name.casefold())
        appearance = clean_appearance(entry.appearance) or ""
        cleaned.append(
            entry.model_copy(
                update={"name": name, "description": description, "appearance": appearance}
            )
        )
    return cleaned[:MAX_USABLE_OBJECTS]


def clean_furnishing(
    raw: SceneFurnishing, scene: Any, object_names: list[str], *, include_objects: bool
) -> SceneFurnishing:
    """Drops repeats and empty entries and keeps the suggestion within the scene's limits."""
    present = [*(scene.decorative_objects or []), *object_names]
    taken = {str(name).strip().casefold() for name in present}
    # Objects first: something suggested twice is worth more as a usable object.
    objects = _clean_objects(raw.objects, taken) if include_objects else []
    return SceneFurnishing(
        decorations=_clean_decorations(raw.decorations, taken, free_decorations(scene)),
        objects=objects,
    )
