"""Blueprint converter for dice checks on NPCs, items, scenes and exits.

``check: Talk Brom into opening the gate | cha hard | id: gate | guard: tw.flags.get('met') |
bonus: The captain's letter = 2 if tw.player.has_item('LETTER') | secret: ... | fumble: ... |
on_success: tw.flags.set('gate_open', True) | retry``
"""

from __future__ import annotations

import re
from typing import Any

from backend.engine.blueprint.converters import STAT_ALIASES
from backend.engine.checks.authored import normalize_checks
from backend.engine.checks.core import LEVELS

_FIELDS = {
    "id": "id",
    "guard": "guard_expression",
    "secret": "secret",
    "on_success": "on_success_script",
    "on_failure": "on_failure_script",
    "on_fail": "on_failure_script",
}
_GRADES = ("critical", "success", "narrow", "failure", "fumble")
_BONUS = re.compile(r"^(?P<label>.+?)\s*=\s*(?P<value>[+-]?\d+)(?:\s+if\s+(?P<guard>.+))?$")


def _bonus(raw: str) -> dict[str, Any]:
    match = _BONUS.match(raw)
    if not match:
        raise ValueError(f"expected 'bonus: label = number', optionally 'if <guard>', got '{raw}'")
    bonus = {"label": match["label"], "value": int(match["value"])}
    return {**bonus, "if": match["guard"]} if match["guard"] else bonus


def _level(check: dict[str, Any], words: str) -> None:
    """``cha hard``: attribute and level, both optional, in any order."""
    for word in words.lower().replace("very hard", "very_hard").split():
        stat = STAT_ALIASES.get(word, word)
        if word in LEVELS:
            check["difficulty"] = word
        elif stat in ("strength", "dexterity", "intelligence", "wisdom", "charisma"):
            check["stat"] = stat
        else:
            raise ValueError(
                f"unknown check option '{word}'; expected an attribute, a level "
                f"({', '.join(LEVELS)}) or 'key: value'"
            )


def _option(check: dict[str, Any], option: str) -> None:
    key, sep, value = option.partition(":")
    key, value = key.strip().lower(), value.strip()
    if not sep:
        if key == "retry":
            check["retry"] = True
        else:
            _level(check, option)
    elif key in _FIELDS:
        check[_FIELDS[key]] = value
    elif key in _GRADES:
        check.setdefault("outcomes", {})[key] = value
    elif key == "bonus":
        check.setdefault("bonuses", []).append(_bonus(value))
    else:
        raise ValueError(f"unknown check option '{key}'")


def authored_check(raw: str) -> dict[str, Any]:
    head, *options = [part.strip() for part in raw.split("|")]
    if not head:
        raise ValueError("a check needs a text before the first '|'")
    check: dict[str, Any] = {"attempt": head}
    for option in filter(None, options):
        _option(check, option)
    if "id" not in check:
        check["id"] = "_".join(re.findall(r"[A-Za-z0-9]+", head)[:5])
    return (normalize_checks([check]) or [check])[0]
