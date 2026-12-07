"""Library characters as heroes of an adventure (spec sections 5.3-5.5).

With ``character_selection.allow_library`` the player may start with one of their own library
characters. Its hero id is ``library:<character id>``. The session plays an *effective* sheet:
attributes and vitals clamped to the adventure's ``stat_rules`` and only the talents that can
work in this adventure.

A talent is left out when its script or unlock guard does not compile, when an unlock field names
a scene, item or NPC the adventure lacks, or when its script or guard quotes an id-like string
(``"OLD_KEY"``) that is no id of the adventure. The last check is a heuristic: authors of library
talents keep upper-case literals for ids only.
"""

from __future__ import annotations

import ast
import re
from typing import Any, Optional

from backend.engine.characters.hero_details import profile_details
from backend.engine.characters.sheet import ATTRIBUTES, VITALS
from backend.engine.characters.stat_rules import clamp_sheet
from backend.engine.scripting.sandbox import SafeAstInterpreter

LIBRARY_PREFIX = "library:"
_ID_LITERAL = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
_UNLOCK_REFS = (
    "unlock_required_item_id",
    "unlock_required_scene_id",
    "unlock_required_defeated_npc_id",
)
# Adventure JSON columns whose entries carry ids scripts may name.
_ID_LISTS = ("quests", "awards", "sequences", "cutscenes", "character_presets")


def library_hero_id(character_id: str) -> str:
    return f"{LIBRARY_PREFIX}{character_id}"


def library_character_id(hero_id: Any) -> Optional[str]:
    """The library character id of a ``library:<id>`` hero id, else ``None``."""
    text = str(hero_id or "").strip()
    if not text.lower().startswith(LIBRARY_PREFIX):
        return None
    character_id = text[len(LIBRARY_PREFIX) :].strip()
    return character_id or None


def adventure_reference_ids(
    adventure: Any, scene_ids: list[str], entity_ids: list[str]
) -> set[str]:
    """Every id a talent of this adventure could name (upper case)."""
    ids = {str(i).upper() for i in [*scene_ids, *entity_ids] if i}
    for column in _ID_LISTS:
        for entry in getattr(adventure, column, None) or []:
            if isinstance(entry, dict) and entry.get("id"):
                ids.add(str(entry["id"]).upper())
    return ids


def _quoted_ids(code: str) -> set[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return set()
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and _ID_LITERAL.match(node.value)
    }


def talent_works_here(talent: dict[str, Any], known_ids: set[str]) -> bool:
    script = str(talent.get("on_use_script") or "")
    guard = str(talent.get("unlock_guard_expression") or "")
    if SafeAstInterpreter.check_syntax(script) or SafeAstInterpreter.check_expression_syntax(guard):
        return False
    refs = {str(talent.get(key) or "").strip().upper() for key in _UNLOCK_REFS} - {""}
    quoted = _quoted_ids(script) | _quoted_ids(guard)
    quoted.discard(str(talent.get("id") or "").upper())
    return (refs | quoted) <= known_ids


def effective_library_sheet(
    sheet: dict[str, Any], selection: dict[str, Any], known_ids: set[str]
) -> tuple[dict[str, Any], dict[str, int], list[str]]:
    """``(effective sheet, {clamped field: original}, names of left-out talents)``."""
    effective, adjusted = clamp_sheet(sheet, selection.get("stat_rules"))
    talents = list(effective.get("talents") or [])
    kept = [t for t in talents if talent_works_here(t, known_ids)]
    effective["talents"] = kept
    dropped = [str(t.get("name") or t.get("id")) for t in talents if t not in kept]
    return effective, adjusted, dropped


def library_card(
    character_id: str,
    sheet: dict[str, Any],
    selection: dict[str, Any],
    known_ids: set[str],
) -> dict[str, Any]:
    """A selection card for a library character, with what the adventure changed."""
    effective, adjusted, dropped = effective_library_sheet(sheet, selection, known_ids)
    return {
        "id": library_hero_id(character_id),
        "source": "library",
        "name": effective["name"],
        "role": effective["role"],
        "teaser": effective["teaser"],
        "description": effective["description"],
        "profile_image": effective["profile_image"],
        "tags": list(effective["tags"]),
        "attributes": {key: effective[key] for key in ATTRIBUTES},
        "vitals": {key: effective[key] for key in VITALS},
        "adjusted": adjusted,
        "unavailable_talents": dropped,
        **profile_details(effective),
    }
