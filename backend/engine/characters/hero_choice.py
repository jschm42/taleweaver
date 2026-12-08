"""Which heroes a session can start with.

``character_selection.hero_sources`` decides the kinds: the adventure's prepared characters
(``roster.load_roster``; in ``fixed`` mode only the preselected one), the player's own library
characters as ``library:<id>`` (``library_heroes.py``, plus a new one the player creates at the
start), or both, picked kind first. An adventure that offers prepared characters but has none
is not playable: the selection says so (``playable``) and offers the Ghost (``GHOST``,
``roster.ghost_sheet``) as a card, and a start without a hero raises ``NoCharactersError``. An
adventure played with own characters only always needs a choice (``HeroChoiceRequiredError``).
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.hero_details import profile_details
from backend.engine.characters.library_heroes import library_character_id
from backend.engine.characters.presets import find_preset, offers_prepared
from backend.engine.characters.roster import ghost_sheet
from backend.engine.characters.sheet import ATTRIBUTES, GHOST_HERO_ID, VITALS

NO_CHARACTERS_MESSAGE = (
    "This adventure has no playable character. Its author has to add one in the editor "
    "(Protagonist page); until then you can only play as the Ghost."
)


class UnknownHeroError(ValueError):
    """The requested hero is not offered by the adventure."""


HERO_CHOICE_REQUIRED_MESSAGE = (
    "This adventure is played with your own characters. Choose or create one when you start it "
    "from the adventure list."
)


class NoCharactersError(ValueError):
    """The adventure has no character and the player did not choose the Ghost."""


class HeroChoiceRequiredError(ValueError):
    """Own characters only, and the start named none."""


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
        **profile_details(character),
    }


def _prepared_cards(characters: list[dict[str, Any]], selection: dict[str, Any]) -> list[dict]:
    """The adventure's characters on offer: none, the preselected one (``fixed``) or all."""
    if not offers_prepared(selection):
        return []
    if not characters:
        return [character_card(ghost_sheet(), source="ghost")]
    if selection["mode"] == "fixed":
        characters = [find_preset(characters, selection["default_hero_id"]) or characters[0]]
    return [character_card(c) for c in characters]


def _must_ask(selection: dict[str, Any], playable: bool, prepared: list[dict]) -> bool:
    """The start shows the selection instead of playing the preselected hero right away."""
    return not playable or selection["allow_library"] or len(prepared) > 1


def hero_choices(
    adventure: Any,
    characters: list[dict[str, Any]],
    selection: dict[str, Any],
    library_cards: Optional[list[dict[str, Any]]] = None,
    can_redraw: bool = False,
) -> dict[str, Any]:
    """Selection payload: the kinds on offer, the preselected hero and one card per hero.

    ``library_cards`` come from ``library_heroes.library_card`` (only with ``allow_library``);
    ``can_redraw`` says whether image generation is ready for the portrait redraw. ``ask``
    tells the client to open the selection (``can_create``: it may offer a new character;
    ``can_draw_portrait``: it may draw that character's portrait).
    """
    prepared = _prepared_cards(characters, selection)
    library_cards = (library_cards or []) if selection["allow_library"] else []
    heroes = prepared + library_cards
    playable = bool(characters) or not offers_prepared(selection)
    default_id = selection["default_hero_id"] if prepared and characters else ""
    return {
        "hero_sources": selection["hero_sources"],
        "mode": selection["mode"] if len(prepared) > 1 else "fixed",
        "ask": _must_ask(selection, playable, prepared),
        "can_create": selection["allow_library"],
        "default_hero_id": default_id or (heroes[0]["id"] if heroes else ""),
        "known_tags": selection["known_tags"],
        "allow_library": selection["allow_library"],
        "portrait_redraw": bool(selection["allow_portrait_redraw"] and can_redraw),
        "can_draw_portrait": bool(selection["allow_library"] and can_redraw),
        "playable": playable,
        "no_characters_message": "" if playable else NO_CHARACTERS_MESSAGE,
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
    while an adventure with prepared characters has none. Raises ``UnknownHeroError`` for an id
    not offered, ``HeroChoiceRequiredError`` when only own characters are played and none was
    named, and ``NoCharactersError`` when there is nothing to play.
    """
    wanted = str(requested or "").strip()
    if library_character_id(wanted):
        return _requested_library(selection, wanted)
    if not offers_prepared(selection):
        if wanted:
            raise UnknownHeroError(wanted)
        raise HeroChoiceRequiredError(HERO_CHOICE_REQUIRED_MESSAGE)
    if wanted.upper() == GHOST_HERO_ID:
        if characters:
            raise UnknownHeroError(wanted)
        return GHOST_HERO_ID
    if not characters:
        raise NoCharactersError(NO_CHARACTERS_MESSAGE)
    if selection["mode"] != "choose" or not wanted:
        default_id: str = selection["default_hero_id"]
        return default_id
    if find_preset(characters, wanted):
        return wanted.upper()
    raise UnknownHeroError(wanted.upper())
