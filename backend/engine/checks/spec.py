"""An authored check (``{"stat", "difficulty", "bonuses", ...}``), e.g. on a dialog option."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.engine.checks.core import (
    CheckBonus,
    normalize_bonuses,
    normalize_level,
    normalize_stat,
)

MAX_BONUSES = 6
_MAX_REASON = 200
_MAX_GUARD = 500
_MAX_ID = 64


def _bonus(raw: Any) -> dict[str, Any] | None:
    checked = normalize_bonuses([raw])
    if not checked:
        return None
    entry: dict[str, Any] = {"label": checked[0].label, "value": checked[0].value}
    guard = str(raw.get("if") or raw.get("condition") or "").strip()[:_MAX_GUARD]
    return {**entry, "if": guard} if guard else entry


def normalize_check(raw: Any) -> dict[str, Any] | None:
    """The stored form of an authored check; None when ``raw`` is not one."""
    if not isinstance(raw, Mapping) or not raw.get("stat"):
        return None
    entries = raw.get("bonuses")
    bonuses = [_bonus(b) for b in entries[:MAX_BONUSES]] if isinstance(entries, list) else []
    return {
        "stat": normalize_stat(raw.get("stat")),
        "difficulty": normalize_level(raw.get("difficulty")),
        "npc": str(raw.get("npc") or "").strip().upper()[:_MAX_ID] or None,
        "reason": " ".join(str(raw.get("reason") or "").split())[:_MAX_REASON],
        "bonuses": [b for b in bonuses if b],
        # May be tried again although nothing changed.
        "retry": bool(raw.get("retry")),
        # False: the author's own code sets the price of a narrow success.
        "partial_cost": raw.get("partial_cost") is not False,
    }


def settle_bonuses(check: dict[str, Any], context: Any) -> dict[str, Any]:
    """The check with only those bonuses whose condition (``if``) holds right now."""
    # Lazy import: switch_service depends on the scripting context module.
    from backend.engine.interaction.switch_service import SwitchService

    kept = [
        {"label": b["label"], "value": b["value"]}
        for b in check["bonuses"]
        if not b.get("if") or SwitchService.evaluate_gate_expression(b["if"], context)[0]
    ]
    return {**check, "bonuses": kept}


def spec_bonuses(check: Mapping[str, Any]) -> tuple[CheckBonus, ...]:
    return normalize_bonuses(check.get("bonuses"))
