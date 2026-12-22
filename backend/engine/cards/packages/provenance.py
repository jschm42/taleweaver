"""Where a card or deck comes from, and whether it still is what its author released.

An installed work is an *original* as long as its content has the hash stored at install time.
Originals are read-only: changes go into a copy, which is a work of its own and names its source
(``based_on``). A picture the player gave to an original that came without artwork is personal:
it does not count as a change and never leaves the collection. Only pictures of core cards travel, with
the player's own decks (``core_pictures.py``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Optional

from backend.engine.cards.models import BasedOn, CardDefinition
from backend.engine.cards.packages.content import card_hash, file_digest
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck

CORE_PREFIX = "CORE:"
OWN_PROMPT_KEY = "own_image_prompt"


class CardState(StrEnum):
    CORE = "core"
    OWN = "own"
    ORIGINAL = "original"
    # Installed and changed before originals became read-only.
    MODIFIED = "modified"


@dataclass(frozen=True)
class CardStatus:
    state: CardState
    art_editable: bool = True

    @property
    def locked(self) -> bool:
        """Only a copy can be changed."""
        return self.state in (CardState.CORE, CardState.ORIGINAL)


def as_released(row: UserCard, card: CardDefinition) -> CardDefinition:
    """``card`` without the image settings the player used for a personal picture."""
    stored: dict[str, Any] = row.definition or {}
    return card.model_copy(update={key: stored.get(key) for key in ("image_style", "image_prompt")})


def _came_without_art(row: UserCard, card: CardDefinition) -> bool:
    return bool(row.source_hash) and card_hash(as_released(row, card), None) == row.source_hash


def card_status(row: Optional[UserCard], card: CardDefinition) -> CardStatus:
    """Reads the image file of installed cards; run many of them outside the event loop."""
    if card.origin == "base":
        return CardStatus(CardState.CORE, art_editable=False)
    if row is None or not row.source_hash:
        return CardStatus(CardState.OWN)
    if _came_without_art(row, card):
        return CardStatus(CardState.ORIGINAL)
    if card_hash(as_released(row, card), file_digest(card.image_url)) == row.source_hash:
        return CardStatus(CardState.ORIGINAL, art_editable=False)
    return CardStatus(CardState.MODIFIED)


def has_personal_art(row: UserCard, card: CardDefinition) -> bool:
    return bool(card.image_url) and _came_without_art(row, card)


def current_card_hash(row: UserCard, card: CardDefinition) -> str:
    """The hash of the card's content, whatever personal picture it shows."""
    if row.source_hash and card_status(row, card).state is CardState.ORIGINAL:
        return row.source_hash
    return card_hash(card, file_digest(card.image_url))


def _installed_source(row: UserCard, card: CardDefinition) -> BasedOn:
    return BasedOn(
        name=card.name, author=card.author, version=card.version, origin_id=str(row.origin_id)
    )


def source_of_copy(row: Optional[UserCard], card: CardDefinition) -> Optional[BasedOn]:
    """What a copy of ``card`` is based on; copies of own works pass on their source."""
    if card.origin == "base":
        return BasedOn(name=card.name, version=card.version, origin_id=CORE_PREFIX + card.id)
    if row is not None and row.source_hash:
        return _installed_source(row, card)
    return card.based_on


def detach_card(row: UserCard, card: CardDefinition, author: Optional[str]) -> CardDefinition:
    """Turns a changed installed card into a work of the player that names its source."""
    own = card.model_copy(
        update={"based_on": _installed_source(row, card), "author": author, "origin": "own"}
    )
    row.definition = own.model_dump(mode="json", exclude={"image_url"})
    row.origin = "own"
    row.origin_id = row.source_release = row.source_hash = None
    return own


def deck_source(row: UserCardDeck) -> Optional[dict[str, Any]]:
    """What a copy of the deck is based on."""
    credits = row.credits or {}
    if not row.source_hash:
        return credits.get("based_on")
    return BasedOn(
        name=row.name,
        author=credits.get("author") or None,
        version=row.source_release or "1.0.0",
        origin_id=str(row.origin_id),
    ).model_dump()


def detach_deck(row: UserCardDeck, author: str) -> None:
    """Turns an installed deck into a work of the player that names its source."""
    row.credits = {**(row.credits or {}), "author": author, "based_on": deck_source(row)}
    row.origin_id = row.source_release = row.source_hash = None
