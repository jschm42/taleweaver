"""The system message of a check (parsed again by the client's dice badge, ``diceRolls.ts``)."""

from __future__ import annotations

from backend.engine.checks.core import (
    CRITICAL,
    FAILURE,
    FUMBLE,
    NARROW,
    SUCCESS,
    CheckOutcome,
)

GRADE_LABELS: dict[str, str] = {
    CRITICAL: "CRITICAL SUCCESS",
    SUCCESS: "SUCCESS",
    NARROW: "NARROW SUCCESS",
    FAILURE: "FAILURE",
    FUMBLE: "FUMBLE",
}


def _signed(value: int) -> str:
    return f"+ {value}" if value >= 0 else f"- {-value}"


def check_message(outcome: CheckOutcome) -> str:
    odds = outcome.odds
    level = odds.level.replace("_", " ")
    head = f"**{odds.stat.upper()} CHECK** ({level} · {odds.chance}%): {outcome.reason}".rstrip()
    if outcome.repeated:
        return (
            f"{head}\nNothing has changed since the last attempt, so it fails again. "
            "Try another way, or come back with something new."
        )
    bonus = ""
    if odds.bonuses:
        labels = ", ".join(f"{b.label} {b.value:+d}" for b in odds.bonuses)
        bonus = f" {_signed(odds.bonus)} ({labels})"
    return (
        f"{head}\nRoll: {outcome.die} {_signed(odds.attribute)}{bonus} = **{outcome.total}** "
        f"(vs {odds.target}) -> **{GRADE_LABELS[outcome.grade]}**"
    )


_GRADE_DIRECTIONS = {
    "critical": (
        "a brilliant success. The goal is reached and something small goes better than hoped "
        "(mood, style, a good impression; no extra items or rewards)."
    ),
    "success": "a success. The goal is reached.",
    "narrow": (
        "only just a success. The goal is reached, but it costs something: effort, noise, time "
        "or a small complication. Show that price."
    ),
    "failure": (
        "a FAILURE. The goal is NOT reached. Show what goes wrong and leave room for another way. "
        "Do not narrate even a partial success."
    ),
    "fumble": (
        "a FUMBLE. The goal is NOT reached and the attempt visibly makes things a little worse "
        "(embarrassment, noise, attention). Do not invent injuries, losses or deaths."
    ),
}


def check_direction(attempt: str, grade: str) -> str:
    """How the narrator has to tell the result."""
    return (
        f"'{attempt}' is {_GRADE_DIRECTIONS[grade]} "
        "This was decided by the dice; never mention dice, numbers or attributes."
    )
