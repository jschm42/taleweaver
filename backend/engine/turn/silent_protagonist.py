"""Pass 2 texts for the player's silent protagonist option (``SessionState.silent_protagonist``).

With the option on, the narrator never gives the protagonist spoken lines the player did not write.
Off (default), the protagonist may speak autonomously in the narration.
"""

from typing import Any

from backend.core import prompts


def is_silent_protagonist(state: Any) -> bool:
    """True when the session keeps the protagonist silent."""
    return bool(getattr(state, "silent_protagonist", False))


def silent_protagonist_rule(state: Any) -> str:
    """The static narration rule, or ``""`` when the protagonist may speak."""
    if not is_silent_protagonist(state):
        return ""
    return prompts.GM_SILENT_PROTAGONIST_RULE


def silent_protagonist_reminder(state: Any, avatar: Any) -> str:
    """The per-turn reminder naming the hero, or ``""`` when the protagonist may speak."""
    if not is_silent_protagonist(state):
        return ""
    name = getattr(avatar, "name", None) if avatar else None
    hero_name = (name or "The protagonist").strip() or "The protagonist"
    return (
        f"SILENT PROTAGONIST: {hero_name} stays silent at all times. Do NOT generate any spoken "
        f"dialogue lines for {hero_name} unless the player explicitly wrote speech for them in "
        f"their latest input. Never let {hero_name} speak autonomously."
    )
