"""How image prompts for Talewyrd are written: short, with one motif.

Low-cost image models lose track of long prompts: they mix up attributes, drop half of the
objects or crowd the picture. A card is shown small anyway, so one clear motif in front of one
easily recognized place reads best.
"""

from __future__ import annotations

import re
from typing import Final

MAX_ART_PROMPT_WORDS: Final = 40

ART_PROMPT_RULES: Final = (
    "one motif doing one simple thing, with at most two visual traits. Then the place behind it: "
    "a real setting that fits the motif, with one or two large shapes such as a ruined tower or "
    "misty hills, never an empty or plain backdrop, plus one light or color mood. Two plain "
    "sentences, 18 to 32 words, the motif first. Only things a camera could see: no names, lore, "
    "feelings or game terms. No crowds, no second character, no lists of clothes, gear, materials "
    "or textures, no small details in the background, no art style and no quality buzzwords"
)
ART_PROMPT_SYSTEM_PROMPT: Final = (
    "You write image prompts for a low-cost image model that gets confused by detail. "
    f"Describe {ART_PROMPT_RULES}. "
    "Keep it safe for standard image filters: no gore, nothing sexual. "
    "Answer with the English prompt only.\n"
    "Example: A grey fox with glowing ember eyes leaps over a stone wall. Behind it a dark pine "
    "forest with a burning watchtower, warm orange light."
)
_SENTENCE_END: Final = re.compile(r"(?<=[.!?])\s+")


def art_prompt_request(
    *, prompt: str, name: str, description: str, target_type: str, format_note: str
) -> str:
    """The user message: rewrite ``prompt``, or write one from the description when it is empty."""
    picture = f"Picture: {target_type}, {format_note}"
    if prompt:
        return (
            f"{picture}\nCurrent prompt: {prompt}\n\n"
            "Rewrite it by the rules. Keep its main motif and its setting, and drop what is not "
            "needed. Add a fitting setting when it has none, and no other details."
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
