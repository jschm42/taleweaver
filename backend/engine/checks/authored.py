"""Checks an author places on a character, object, scene or exit.

Stored as a list ``checks`` (``WorldScene.checks``, ``WorldExit.checks``, an entity's
``metadata_json["checks"]``). On a character they are conversation goals: what the player may talk
it into. The Game Master only recognises that the player tries one of them (``check_id``); level,
condition and outcome are the author's. ``secret`` reaches the narrator after a success only,
``outcomes`` holds a stage direction per grade.

``red_lines`` (``metadata_json["red_lines"]`` of a character) are things it never does; no roll.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.engine.checks.core import CRITICAL, FAILURE, FUMBLE, NARROW, SUCCESS
from backend.engine.checks.spec import normalize_check
from backend.engine.checks.state import solved_checks

CHECKS_FIELD = "checks"
RED_LINES_FIELD = "red_lines"
MAX_CHECKS = 8
MAX_RED_LINES = 5
_MAX_ATTEMPT = 200
_MAX_SECRET = 450
_GRADES = (CRITICAL, SUCCESS, NARROW, FAILURE, FUMBLE)
_MAX_SCRIPT = 20000
_ID_INVALID = re.compile(r"[^A-Z0-9_]+")

_MECHANICS_HINT = (
    "When the player's action clearly pursues one of these, request exactly this one check in "
    "`requested_skill_checks` with its `check_id`. Never treat it as reached without the check. "
    "Just talking about the topic is no attempt."
)


@dataclass(frozen=True)
class PlacedCheck:
    """An authored check within the player's reach."""

    key: str
    owner_name: str
    npc_id: str
    check: dict[str, Any]

    @property
    def owner(self) -> str:
        """The character, object or scene the check stands on; an exit is ``FROM_TO_TARGET``."""
        return self.key.rsplit(".", 1)[0]


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _slug(value: Any) -> str:
    return _ID_INVALID.sub("_", str(value or "").upper()).strip("_")[:40]


def _outcomes(raw: Any) -> dict[str, str]:
    texts = raw if isinstance(raw, Mapping) else {}
    return {g: text for g in _GRADES if (text := _text(texts.get(g), _MAX_SECRET))}


def _authored(raw: Any, index: int) -> dict[str, Any] | None:
    attempt = _text(raw.get("attempt"), _MAX_ATTEMPT) if isinstance(raw, Mapping) else ""
    check = normalize_check({**raw, "stat": raw.get("stat") or "charisma"}) if attempt else None
    if check is None:
        return None
    return {
        "id": _slug(raw.get("id")) or f"CHECK_{index + 1}",
        "attempt": attempt,
        "stat": check["stat"],
        "difficulty": check["difficulty"],
        "bonuses": check["bonuses"],
        "retry": check["retry"],
        "guard_expression": str(raw.get("guard_expression") or "").strip()[:500],
        "secret": _text(raw.get("secret"), _MAX_SECRET),
        "outcomes": _outcomes(raw.get("outcomes")),
        "on_success_script": str(raw.get("on_success_script") or "").strip()[:_MAX_SCRIPT],
        "on_failure_script": str(raw.get("on_failure_script") or "").strip()[:_MAX_SCRIPT],
    }


def normalize_checks(raw: Any) -> list[dict[str, Any]] | None:
    """The stored form of an authored list; None when it holds no usable check."""
    entries = raw if isinstance(raw, list) else []
    checks: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(entries):
        check = _authored(entry, index)
        if check:
            checks.setdefault(check["id"], check)
    return list(checks.values())[:MAX_CHECKS] or None


def normalize_red_lines(raw: Any) -> list[str] | None:
    entries = raw if isinstance(raw, list) else []
    lines = [text for entry in entries if (text := _text(entry, _MAX_ATTEMPT))]
    return lines[:MAX_RED_LINES] or None


def store_authored_checks(metadata: dict[str, Any], values: Mapping[str, Any]) -> None:
    """Writes ``checks`` / ``red_lines`` into an entity's metadata; only the given keys change."""
    for field, normalize in (
        (CHECKS_FIELD, normalize_checks),
        (RED_LINES_FIELD, normalize_red_lines),
    ):
        if values.get(field) is None:
            continue
        stored = normalize(values[field])
        if stored:
            metadata[field] = stored
        else:
            metadata.pop(field, None)


def _metadata(entity: Any) -> dict[str, Any]:
    raw = getattr(entity, "metadata_json", None)
    return raw if isinstance(raw, dict) else {}


def _is_npc(entity: Any) -> bool:
    return str(entity.entity_type or "").upper() == "NPC"


def exit_owner(way: Any) -> str:
    return f"{way.from_scene_id}_TO_{way.to_scene_id}"


def lock_left_to_script(rolled: Any, owner: str) -> bool:
    """True when a check on this lock just succeeded and its script decides whether it opens.

    ``rolled``: ``manager.rolled_check``. The script runs after the guardrails, so a missing key
    must not be reported as a failure of the attempt.
    """
    if not rolled:
        return False
    placed, outcome = rolled
    return placed.owner == owner and outcome.success and bool(placed.check["on_success_script"])


def _placed(owner: str, name: str, npc_id: str, raw: Any) -> list[PlacedCheck]:
    return [
        PlacedCheck(f"{owner}.{check['id']}", name, npc_id, check)
        for check in normalize_checks(raw) or []
    ]


def checks_in_reach(scene: Any, exits: Iterable[Any], entities: Iterable[Any]) -> list[PlacedCheck]:
    """Every authored check of the scene, its exits and the visible characters and objects."""
    found = _placed(str(scene.id), str(scene.label or scene.id), "", scene.checks) if scene else []
    for way in exits:
        found += _placed(exit_owner(way), str(way.label or "the way"), "", way.checks)
    for entity in entities:
        npc_id = str(entity.id) if _is_npc(entity) else ""
        raw = _metadata(entity).get(CHECKS_FIELD)
        found += _placed(str(entity.id), str(entity.name or entity.id), npc_id, raw)
    return found


def find_check(placed: Iterable[PlacedCheck], check_id: Any) -> PlacedCheck | None:
    """The check Pass 1 named; its own ID without the owner is enough when it is unique."""
    wanted = str(check_id or "").strip().upper()
    if not wanted:
        return None
    known = list(placed)
    exact = [p for p in known if p.key.upper() == wanted]
    short = [p for p in known if p.check["id"] == wanted]
    return exact[0] if exact else short[0] if len(short) == 1 else None


def authored_checks_block(
    entity_states: Any,
    open_checks: Iterable[PlacedCheck],
    in_reach: Iterable[PlacedCheck],
    entities: Iterable[Any],
    *,
    for_mechanics: bool,
) -> str:
    """The AUTHORED CHECKS block of the CURRENT STATE; empty when there is nothing to say."""
    lines = []
    open_lines = [
        f"- {p.key} ({p.owner_name}): {p.check['attempt']}"
        if for_mechanics
        else f"- {p.owner_name}: {p.check['attempt']}"
        for p in open_checks
    ]
    if open_lines and for_mechanics:
        lines += [
            "AUTHORED CHECKS (what the player may attempt here):",
            *open_lines,
            _MECHANICS_HINT,
        ]
    elif open_lines:
        head = "NOT REACHED YET (never narrate one as reached unless CHECK RESULT says so):"
        lines += [head, *open_lines]
    solved = solved_checks(entity_states)
    known = [f"- {p.owner_name}: {p.check['secret']}" for p in in_reach if p.key in solved]
    known = [line for line in known if not line.endswith(": ")]
    if known:
        lines += ["ALREADY REVEALED TO THE PROTAGONIST:", *known]
    limits = [
        f"- {entity.name}: {limit}"
        for entity in entities
        if _is_npc(entity)
        for limit in normalize_red_lines(_metadata(entity).get(RED_LINES_FIELD)) or []
    ]
    if limits:
        lines += ["RED LINES (never happens, whatever the player says; no check for it):", *limits]
    return "\n\n" + "\n".join(lines) if lines else ""
