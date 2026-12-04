"""Which heroes a session can start with.

The adventure's characters come from ``roster.load_roster``; with ``allow_library`` the player's
own library characters join as ``library:<id>`` (``library_heroes.py``). An adventure without
characters is not playable: the selection says so (``playable``) and offers the Ghost
(``GHOST``, ``roster.ghost_sheet``) as a card, and a start without a hero raises
``NoCharactersError``.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.library_heroes import library_character_id
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import ghost_sheet
from backend.engine.characters.sheet import ATTRIBUTES, GHOST_HERO_ID, VITALS

NO_CHARACTERS_MESSAGE = (
    "This adventure has no playable character. Its author has to add one in the editor "
    "(Protagonist page); until then you can only play as the Ghost."
)


class UnknownHeroError(ValueError):
    """The requested hero is not offered by the adventure."""


class NoCharactersError(ValueError):
    """The adventure has no character and the player did not choose the Ghost."""


def character_card(character: dict[str, Any], source: str = "adventure") -> dict[str, Any]:
    return {
        "id": character["id"],
        "source": source,
        "name": character["name"],
        "role": character["role"],
        "teaser": character["teaser"],
        "description": character["description"],
        "profile_image": character["profile_image"],
        "tags": list(character["tags"]),
        "attributes": {key: character[key] for key in ATTRIBUTES},
        "vitals": {key: character[key] for key in VITALS},
    }


def hero_choices(
    adventure: Any,
    characters: list[dict[str, Any]],
    selection: dict[str, Any],
    library_cards: Optional[list[dict[str, Any]]] = None,
    can_redraw: bool = False,
) -> dict[str, Any]:
    """Selection payload: mode, preselected hero and one card per hero.

    ``library_cards`` come from ``library_heroes.library_card`` (only with ``allow_library``);
    ``can_redraw`` says whether image generation is ready for the portrait redraw.
    """
    library_cards = library_cards or []
    heroes = [character_card(c) for c in characters] + library_cards
    if not characters:
        heroes.append(character_card(ghost_sheet(), source="ghost"))
    return {
        "mode": selection["mode"] if len(heroes) > 1 else "fixed",
        "default_hero_id": selection["default_hero_id"] if characters else heroes[0]["id"],
        "known_tags": selection["known_tags"],
        "allow_library": selection["allow_library"],
        "portrait_redraw": bool(selection["allow_portrait_redraw"] and can_redraw),
        "playable": bool(characters),
        "no_characters_message": "" if characters else NO_CHARACTERS_MESSAGE,
        "heroes": heroes,
        # The selection screen wears the adventure's dialog skin (no session skin exists yet).
        "ui_theme": getattr(adventure, "ui_theme", None),
        "adventure_tone": getattr(adventure, "selected_tone", None),
    }


def _requested_library(selection: dict[str, Any], requested: str) -> str:
    if selection["allow_library"]:
        return requested
    raise UnknownHeroError(requested)


def resolve_hero_id(
    characters: list[dict[str, Any]], selection: dict[str, Any], requested: Optional[str]
) -> str:
    """The hero a session starts with.

    ``fixed`` mode (or no request) plays the preselected character; a library hero id is
    returned as given (the caller loads it for the current user only). ``GHOST`` is offered only
    while the adventure has no character. Raises ``UnknownHeroError`` for an id not offered and
    ``NoCharactersError`` when there is nothing to play.
    """
    wanted = str(requested or "").strip()
    if library_character_id(wanted):
        return _requested_library(selection, wanted)
    if wanted.upper() == GHOST_HERO_ID:
        if characters:
            raise UnknownHeroError(wanted)
        return GHOST_HERO_ID
    if not characters:
        raise NoCharactersError(NO_CHARACTERS_MESSAGE)
    if selection["mode"] != "choose" or not wanted:
        return selection["default_hero_id"]
    if find_preset(characters, wanted):
        return wanted.upper()
    raise UnknownHeroError(wanted.upper())
