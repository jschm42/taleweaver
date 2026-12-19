"""Which library packages a player already has, and in which release."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck
from backend.services.card_library.models import CardLibraryEntry
from backend.services.library_core.versions import is_newer_version, version_tuple


@dataclass(frozen=True)
class Owned:
    """Origin id -> release; a player's own originals have no release."""

    cards: dict[str, Optional[str]]
    decks: dict[str, tuple[str, Optional[str]]]

    def state(self, entry: CardLibraryEntry) -> dict[str, Any]:
        """The install state of one package as the library browser shows it.

        A card pack counts as installed once every card of it is in the collection; its release is
        the oldest one among them.
        """
        ids = {card.origin_id for card in entry.cards if card.origin_id}
        owned = ids & set(self.cards)
        deck_id: Optional[str] = None
        release: Optional[str] = None
        if entry.kind == "deck":
            deck_id, release = self.decks.get(entry.id, (None, None))
            installed = deck_id is not None
        else:
            installed = bool(ids) and owned == ids
            releases = [found for key in owned if (found := self.cards[key])]
            release = min(releases, key=version_tuple) if installed and releases else None
        return {
            "installed": installed,
            "installed_version": release,
            "update_available": installed and is_newer_version(entry.version, release),
            "owned_cards": len(owned),
            "deck_id": deck_id,
        }


async def load_owned(db: AsyncSession, user_id: str) -> Owned:
    cards = await db.execute(
        select(UserCard.origin_id, UserCard.source_release).where(
            UserCard.user_id == user_id, UserCard.origin_id.is_not(None)
        )
    )
    decks = await db.execute(
        select(UserCardDeck.origin_id, UserCardDeck.id, UserCardDeck.source_release).where(
            UserCardDeck.user_id == user_id, UserCardDeck.origin_id.is_not(None)
        )
    )
    return Owned(
        cards={str(origin): release for origin, release in cards.all()},
        decks={str(origin): (deck_id, release) for origin, deck_id, release in decks.all()},
    )
