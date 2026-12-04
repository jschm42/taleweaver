"""Adventure-level hero data: the characters and the selection settings.

* ``character_presets``: the adventure's playable characters, full sheets
  (``character.normalize_character``). An adventure needs at least one to be started.
* ``character_selection``: ``{mode, default_hero_id, known_tags, allow_library,
  allow_portrait_redraw, stat_rules, library_kit, roster_version}``. ``mode`` ``fixed`` plays the
  preselected character without asking, ``choose`` shows the selection (only with more than one
  hero to pick); ``allow_library`` adds the player's own library characters there (clamped by
  ``stat_rules``, ``stat_rules.py``), who start with ``library_kit``. ``roster_version`` 2 marks
  an adventure whose characters are stored here only; older adventures still have a template
  protagonist (``roster.py`` reads them as a one-character adventure).
"""

from __future__ import annotations

from typing import Any

from backend.engine.characters.character import normalize_character, normalize_kit
from backend.engine.characters.sheet import normalize_preset_id, normalize_tags
from backend.engine.characters.stat_rules import normalize_stat_rules

MAX_PRESETS = 12
SELECTION_MODES = ("fixed", "choose")
ROSTER_VERSION = 2


def normalize_presets(raw: Any) -> list[dict[str, Any]]:
    """Valid characters with unique ids, at most ``MAX_PRESETS``."""
    characters: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sheet in (normalize_character(entry) for entry in (raw if isinstance(raw, list) else [])):
        if not sheet or sheet["id"] in seen:
            continue
        seen.add(sheet["id"])
        characters.append(sheet)
    return characters[:MAX_PRESETS]


def is_roster(raw_selection: Any) -> bool:
    """The adventure stores its characters only in ``character_presets``."""
    return isinstance(raw_selection, dict) and raw_selection.get("roster_version") == ROSTER_VERSION


def normalize_selection(raw: Any, presets: list[dict[str, Any]]) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    mode = str(data.get("mode") or "fixed").strip().lower()
    ids = [preset["id"] for preset in presets]
    default_id = normalize_preset_id(data.get("default_hero_id"))
    selection = {
        "mode": mode if mode in SELECTION_MODES else "fixed",
        "default_hero_id": default_id if default_id in ids else (ids[0] if ids else ""),
        "known_tags": normalize_tags(data.get("known_tags")),
        "allow_library": data.get("allow_library") is True,
        "allow_portrait_redraw": data.get("allow_portrait_redraw") is True,
        "stat_rules": normalize_stat_rules(data.get("stat_rules")),
        "library_kit": normalize_kit(data.get("library_kit")),
    }
    if is_roster(data):
        selection["roster_version"] = ROSTER_VERSION
    return selection


def hero_data(adventure: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The adventure's stored ``(characters, selection)``, normalized.

    Use ``roster.load_roster`` where an adventure may still be a legacy one (template
    protagonist); this reads the stored columns only.
    """
    presets = normalize_presets(getattr(adventure, "character_presets", None))
    selection = normalize_selection(getattr(adventure, "character_selection", None), presets)
    return presets, selection


def find_preset(presets: list[dict[str, Any]], hero_id: Any) -> dict[str, Any] | None:
    wanted = str(hero_id or "").strip().upper()
    return next((preset for preset in presets if preset["id"] == wanted), None)
