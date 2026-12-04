"""Which heroes a session can start with, and turning the chosen one into the session avatar.

The default hero is the template ``Avatar`` (id ``HERO``); presets come from
``AdventureTemplate.character_presets``; with ``allow_library`` the player's own library
characters join as ``library:<id>`` (``library_heroes.py``). A preset replaces the profile, portrait, vitals,
attributes, talents and special actions of the cloned template avatar; the items stay, because
they are the adventure's starting kit.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.library_heroes import library_character_id
from backend.engine.characters.presets import find_preset, hero_data
from backend.engine.characters.sheet import ATTRIBUTES, DEFAULT_HERO_ID, VITALS
from backend.engine.manifest_apply.avatar import starting_stats

_PROFILE_FIELDS = ("name", "role", "description", "goal", "character", "appearance", "voice")


class UnknownHeroError(ValueError):
    """The requested hero is not offered by the adventure."""


def _default_card(avatar: Any, selection: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": DEFAULT_HERO_ID,
        "source": "adventure",
        "name": getattr(avatar, "name", None) or "Hero",
        "role": getattr(avatar, "role", None) or "",
        "teaser": selection["default_teaser"],
        "description": getattr(avatar, "description", None) or "",
        "profile_image": getattr(avatar, "profile_image", None),
        "tags": list(selection["default_tags"]),
        "attributes": {key: getattr(avatar, key, None) for key in ATTRIBUTES},
        "vitals": {key: getattr(avatar, f"max_{key}", None) for key in VITALS},
    }


def _preset_card(preset: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": preset["id"],
        "source": "adventure",
        "name": preset["name"],
        "role": preset["role"],
        "teaser": preset["teaser"],
        "description": preset["description"],
        "profile_image": preset["profile_image"],
        "tags": list(preset["tags"]),
        "attributes": {key: preset[key] for key in ATTRIBUTES},
        "vitals": {key: preset[key] for key in VITALS},
    }


def hero_choices(
    adventure: Any,
    template_avatar: Any,
    library_cards: Optional[list[dict[str, Any]]] = None,
    can_redraw: bool = False,
) -> dict[str, Any]:
    """Selection payload: mode, preselected hero and one card per hero.

    ``library_cards`` come from ``library_heroes.library_card`` (only with ``allow_library``);
    ``can_redraw`` says whether image generation is ready for the portrait redraw.
    """
    presets, selection, _extras = hero_data(adventure)
    library_cards = library_cards or []
    heroes = [_default_card(template_avatar, selection)] + [_preset_card(p) for p in presets]
    heroes += library_cards
    has_choice = bool(presets or library_cards)
    return {
        "mode": selection["mode"] if has_choice else "fixed",
        "default_hero_id": selection["default_hero_id"],
        "known_tags": selection["known_tags"],
        "allow_library": selection["allow_library"],
        "portrait_redraw": bool(selection["allow_portrait_redraw"] and can_redraw),
        "heroes": heroes,
        # The selection screen wears the adventure's dialog skin (no session skin exists yet).
        "ui_theme": getattr(adventure, "ui_theme", None),
        "adventure_tone": getattr(adventure, "selected_tone", None),
    }


def resolve_hero_id(adventure: Any, requested: Optional[str]) -> str:
    """The hero a session starts with; raises ``UnknownHeroError`` for an id not offered.

    ``fixed`` mode (or no request) plays the adventure's default hero. A library hero id is
    returned as given; the caller loads it for the current user only.
    """
    presets, selection, _extras = hero_data(adventure)
    if selection["mode"] != "choose" or not requested:
        return selection["default_hero_id"]
    if library_character_id(requested):
        if selection["allow_library"]:
            return str(requested).strip()
        raise UnknownHeroError(str(requested))
    wanted = str(requested).strip().upper()
    if wanted == DEFAULT_HERO_ID or find_preset(presets, wanted):
        return wanted
    raise UnknownHeroError(wanted)


def _apply_preset(avatar: Any, preset: dict[str, Any]) -> None:
    for key in _PROFILE_FIELDS:
        setattr(avatar, key, preset.get(key) or None)
    avatar.name = preset["name"]
    avatar.profile_image = preset.get("profile_image")
    for key in VITALS:
        setattr(avatar, key, preset[key])
        setattr(avatar, f"max_{key}", preset[key])
    for key in ATTRIBUTES:
        setattr(avatar, key, preset[key])
    stats = dict(avatar.stats or {})
    stats.update(
        starting_stats({"talents": preset["talents"], "special_actions": preset["special_actions"]})
    )
    stats["tags"] = list(preset["tags"])
    avatar.stats = stats


def apply_hero(
    adventure: Any, avatar: Any, hero_id: str, sheet: Optional[dict[str, Any]] = None
) -> None:
    """Turns the cloned template avatar into the chosen hero (tags included).

    ``sheet`` is the effective sheet of a library hero; presets are looked up by ``hero_id``.
    """
    presets, selection, _extras = hero_data(adventure)
    preset = sheet or find_preset(presets, hero_id)
    if preset:
        _apply_preset(avatar, preset)
        return
    stats = dict(avatar.stats or {})
    stats["tags"] = list(selection["default_tags"])
    avatar.stats = stats
