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
