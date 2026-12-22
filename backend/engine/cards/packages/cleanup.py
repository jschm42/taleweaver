"""Cards that only came with a deck and stay behind when it is deleted."""

from __future__ import annotations

from backend.engine.cards.packages.plan import Collection, is_card_edited
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck


def _card_ids(deck: UserCardDeck) -> set[str]:
    return {str(entry.get("card_id")) for entry in deck.cards or []}


def unused_cards(deck: UserCardDeck, own: Collection) -> list[UserCard]:
    """Installed cards of ``deck`` that no other deck of the player uses.

    The player's own cards, their copies and cards they changed are never listed.
    """
    elsewhere = {cid for other in own.decks if other.id != deck.id for cid in _card_ids(other)}
    candidates = [own.cards[cid] for cid in _card_ids(deck) - elsewhere if cid in own.cards]
    return sorted(
        (row for row in candidates if row.source_hash and not is_card_edited(row, own.catalog)),
        key=lambda row: row.card_id,
    )
