from typing import Any

SPOILER_SEEKER_AWARD: dict[str, Any] = {
    "key": "SPOILER_SEEKER",
    "title": "Spoiler Seeker",
    "description": "Asked Buzz the fairy for a detailed hint.",
    "tier": "negative",
    "requirement": "Buy a detailed hint from Buzz in this adventure.",
}

GLOBAL_AWARDS: list[dict[str, Any]] = [
    SPOILER_SEEKER_AWARD,
]
