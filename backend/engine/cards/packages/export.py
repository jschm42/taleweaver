"""Builds packages from a player's collection.

Cards and decks get their ``origin_id`` here, on the first export. The caller commits it, so a
later export of the same work carries the same identity.
"""

from __future__ import annotations

import uuid
from typing import Optional

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.deck_cover import CoverSource, deck_cover
from backend.engine.cards.models import (
    CardDefinition,
    DeckEntry,
    RulesVariant,
    default_dice_bag,
)
from backend.engine.cards.packages.content import LoadedCard, LoadedPackage, stored_image
from backend.engine.cards.packages.schema import (
    MAX_CARDS,
    PackageDeck,
    PackageDeckEntry,
    PackageDie,
    PackageError,
    PackageInfo,
    PackageMeta,
)
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck


def _identity(row: UserCard | UserCardDeck) -> str:
    if not row.origin_id:
        row.origin_id = str(uuid.uuid4())
    return row.origin_id


def _own_card(
    card_id: str, catalog: dict[str, CardDefinition], rows: dict[str, UserCard]
) -> LoadedCard:
    if card_id in BASE_SET_CARDS:
        raise PackageError("Base set cards cannot be exported. Every server has them already.")
    if card_id not in catalog or card_id not in rows:
        raise PackageError(f"Card {card_id} was not found in your collection.")
    card = catalog[card_id]
    return LoadedCard(_identity(rows[card_id]), card, stored_image(card.image_url, card.name))


def cards_package(
    card_ids: list[str],
    catalog: dict[str, CardDefinition],
    rows: dict[str, UserCard],
    meta: PackageMeta,
) -> LoadedPackage:
    """The given own cards as one package; a single card names it when no title is set."""
    cards = [_own_card(card_id, catalog, rows) for card_id in dict.fromkeys(card_ids)]
    if len(cards) > MAX_CARDS:
        raise PackageError(f"A package holds at most {MAX_CARDS} cards.")
    title = meta.title.strip() or (cards[0].card.name if len(cards) == 1 else "")
    if not title:
        raise PackageError("Enter a title for the package.")
    # The same selection keeps the same identity without storing it anywhere.
    selection = "|".join(sorted(item.origin_id for item in cards))
    info = PackageInfo(
        **{
            **meta.model_dump(),
            "title": title,
            "origin_id": uuid.uuid5(uuid.NAMESPACE_OID, selection),
        }
    )
    cover = next((item.image for item in cards if item.image), None)
    return LoadedPackage(kind="cards", info=info, cards=cards, cover=cover)


def exported_cover(
    row: UserCardDeck, catalog: dict[str, CardDefinition]
) -> tuple[CoverSource, Optional[str], Optional[str]]:
    """Cover source, card id and image URL as a package carries them.

    The artwork of a base card exists only on this server, so it travels as the deck's own image.
    """
    entries = [DeckEntry.model_validate(entry) for entry in row.cards or []]
    cover = deck_cover(entries, catalog, card_id=row.cover_card_id, image_url=row.cover_image_url)
    source: CoverSource = cover["source"]
    if source == "card" and cover["card_id"] in BASE_SET_CARDS:
        source = "image"
    return source, cover["card_id"] if source == "card" else None, cover["image_url"]


def deck_package(
    row: UserCardDeck,
    catalog: dict[str, CardDefinition],
    rows: dict[str, UserCard],
    meta: PackageMeta,
) -> LoadedPackage:
    """One deck with its dice, cover and every card that is not in the base set."""
    entries = [DeckEntry.model_validate(entry) for entry in row.cards or []]
    if not entries:
        raise PackageError("Add cards to the deck before exporting it.")
    own_ids = [entry.card_id for entry in entries if entry.card_id not in BASE_SET_CARDS]
    source, cover_card_id, cover_url = exported_cover(row, catalog)
    dice = row.dice_bag or [die.model_dump() for die in default_dice_bag()]
    deck = PackageDeck(
        variant=RulesVariant(row.variant),
        image_style=row.image_style,
        cards=[
            PackageDeckEntry(
                card_id=entry.card_id, count=entry.count, base=entry.card_id in BASE_SET_CARDS
            )
            for entry in entries
        ],
        dice_bag=[PackageDie.model_validate(die) for die in dice],
        cover_source=source,
        cover_card_id=cover_card_id,
    )
    info = PackageInfo(
        **{
            **meta.model_dump(),
            "title": row.name,
            "description": row.description or "",
            "origin_id": _identity(row),
        }
    )
    return LoadedPackage(
        kind="deck",
        info=info,
        cards=[_own_card(card_id, catalog, rows) for card_id in own_ids],
        deck=deck,
        cover=stored_image(cover_url, "Deck cover"),
    )
