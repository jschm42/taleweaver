"""How image prompts for Talewyrd are written: short, with one motif.

Low-cost image models lose track of long prompts: they mix up attributes, drop half of the
objects or crowd the picture. A card is shown small anyway, so one clear motif in front of one
easily recognized place reads best.
"""

from __future__ import annotations

import re
from typing import Final

MAX_ART_PROMPT_WORDS: Final = 48

ART_PROMPT_RULES: Final = (
    "one vivid motif caught in a clear pose or moment of action, with two or three distinct "
    "visual traits and a simple camera framing (close-up, low angle, wide shot, or over the "
    "shoulder). Then a concrete setting behind it that matches the card's world — vary places "
    "freely (interiors, workshops, docks, bridges, alleys, caves, gardens, ships, swamps, "
    "deserts, rooftops, snowfields, markets) — with one or two large background shapes and a "
    "specific light and color mood. Two plain sentences, 24 to 38 words, the motif first. Only "
    "things a camera could see: no names, lore, feelings or game terms. No crowds, no second "
    "character, no lists of small gear, no art style and no quality buzzwords. Avoid defaulting "
    "to towers, hills, or empty backdrops"
)
ART_PROMPT_SYSTEM_PROMPT: Final = (
    "You write varied, evocative image prompts for a low-cost image model that gets confused by "
    f"long lists of detail. Describe {ART_PROMPT_RULES}. "
    "Keep it safe for standard image filters: no gore, nothing sexual. "
    "Answer with the English prompt only.\n"
    "Examples:\n"
    "- Low-angle close-up of a brass salamander curling around a cracked lantern, sparks drifting "
    "from its jaw. Inside a soot-darkened glassblower workshop lit by molten amber furnace glow.\n"
    "- Wide shot of a moth-winged courier gliding between laundry lines with a wax-sealed scroll. "
    "Narrow canal street at blue twilight with warm yellow window reflections on the water."
)
_SENTENCE_END: Final = re.compile(r"(?<=[.!?])\s+")


def art_prompt_request(
    *, prompt: str, name: str, description: str, target_type: str, format_note: str
) -> str:
    """The user message: rewrite ``prompt``, or write one from the description when it is empty."""
    picture = f"Picture: {target_type}, {format_note}"
    if prompt:
        return (
            f"{picture}\nName: {name}\nAbout: {description}\n"
            f"User input to keep and enhance: {prompt}\n\n"
            "Enhance the user's input using the rules. Preserve every subject, action, setting, "
            "object, and mood the user asked for, using the name and description only to fill "
            "in missing context. Turn it into two vivid, uncluttered sentences (24 to 38 words) "
            "without dropping or overriding the user's idea."
        )
    return f"{picture}\nName: {name}\nAbout: {description}\n\nWrite the prompt."


def clip_art_prompt(text: str) -> str:
    """Whole sentences up to the word limit; the first one always stays, cut if need be."""
    cleaned = " ".join((text or "").split()).strip("\"'` ")
    if len(cleaned.split()) <= MAX_ART_PROMPT_WORDS:
        return cleaned
    kept: list[str] = []
    for sentence in _SENTENCE_END.split(cleaned):
        words = sentence.split()
        if len(kept) + len(words) > MAX_ART_PROMPT_WORDS:
            break
        kept.extend(words)
    return " ".join(kept or cleaned.split()[:MAX_ART_PROMPT_WORDS]).rstrip(",;:- ")
