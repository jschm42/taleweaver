"""Pass 2 texts for the player's silent protagonist option (``SessionState.silent_protagonist``).

With the option on, the narrator never gives the protagonist spoken lines the player did not write.
Off (default), the protagonist is a voiced character: the narration gives them short lines of their
own. The narration rules only let PRESENT NPCs speak, so the speaking hero needs its own rule.
"""

from typing import Any

from backend.core import prompts


def is_silent_protagonist(state: Any) -> bool:
    """True when the session keeps the protagonist silent."""
    return bool(getattr(state, "silent_protagonist", False))


def silent_protagonist_rule(state: Any) -> str:
    """The static narration rule for the protagonist's voice and personality."""
    voice_rule = (
        prompts.GM_SILENT_PROTAGONIST_RULE
        if is_silent_protagonist(state)
        else prompts.GM_SPEAKING_PROTAGONIST_RULE
    )
    return voice_rule + prompts.GM_PROTAGONIST_PERSONA_RULE


def _hero_name(avatar: Any) -> str:
    name = getattr(avatar, "name", None) if avatar else None
    return (name or "The protagonist").strip() or "The protagonist"


def silent_protagonist_reminder(state: Any, avatar: Any) -> str:
    """The per-turn reminder naming the hero, silent or speaking."""
    hero_name = _hero_name(avatar)
    if not is_silent_protagonist(state):
        return (
            f"SPEAKING PROTAGONIST: {hero_name} is the protagonist and speaks too. When {hero_name} talks to, "
            f"asks, answers or deals with a present character this turn, write at least one line of their own: "
            f'{hero_name}: "Dialogue" (turn the player\'s reported speech into that line). Alone, a short remark '
            f"fits. Let it sound like their personality. If the player wrote words for {hero_name}, use those."
        )
    return (
        f"SILENT PROTAGONIST: {hero_name} stays silent at all times. Do NOT generate any spoken "
        f"dialogue lines for {hero_name} unless the player explicitly wrote speech for them in "
        f"their latest input. Never let {hero_name} speak autonomously."
    )
