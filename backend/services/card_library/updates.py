"""Which installed decks and cards have a newer release in one of the card sources."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from backend.engine.cards.packages.plan import Collection, is_card_edited, is_deck_edited
from backend.services.card_library.models import CardLibrary, CardLibraryEntry
from backend.services.card_library.owned import Owned
from backend.services.card_library.source_access import CardSources
from backend.services.library_core.remote_index import LibraryError
from backend.services.library_core.versions import is_newer_version

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LibraryUpdate:
    """A newer release of one deck or card; ``id`` is its id in the collection."""

    id: str
    source_id: str
    package_id: str
    title: str
    version: str
    installed_version: str
    # Changed since it was installed: the update is offered, but never replaces it unasked.
    edited: bool


async def load_libraries(sources: CardSources) -> list[tuple[str, CardLibrary]]:
    """The index of every source by source id; a source that does not answer is left out."""

    async def load(source_id: str) -> list[tuple[str, CardLibrary]]:
        service = sources.service(source_id)
        if service is None:
            return []
        try:
            return [(source_id, await service.get_library())]
        except LibraryError as exc:
            logger.info("No update check for card source %s: %s", source_id, exc)
            return []

    found = await asyncio.gather(*(load(source.id) for source in sources.sources))
    return [item for items in found for item in items]


def _newest(updates: Iterable[LibraryUpdate]) -> list[LibraryUpdate]:
    """One update per deck or card: the highest version, the first source when equal."""
    best: dict[str, LibraryUpdate] = {}
    for update in updates:
        known = best.get(update.id)
        if known is None or is_newer_version(update.version, known.version):
            best[update.id] = update
    return list(best.values())


def _deck_updates(source_id: str, entry: CardLibraryEntry, own: Collection) -> list[LibraryUpdate]:
    row = next((deck for deck in own.decks if deck.origin_id == entry.id), None)
    if row is None or not row.source_release:
        return []
    edited = is_deck_edited(row, own.catalog)
    return [
        LibraryUpdate(
            row.id, source_id, entry.id, entry.title, entry.version, row.source_release, edited
        )
    ]


def _card_updates(source_id: str, entry: CardLibraryEntry, own: Collection) -> list[LibraryUpdate]:
    packed = {card.origin_id for card in entry.cards if card.origin_id}
    return [
        LibraryUpdate(
            row.card_id,
            source_id,
            entry.id,
            entry.title,
            entry.version,
            row.source_release,
            is_card_edited(row, own.catalog),
        )
        for row in own.cards.values()
        if row.origin_id in packed
        and row.source_release
        and is_newer_version(entry.version, row.source_release)
    ]


def find_updates(
    libraries: list[tuple[str, CardLibrary]], sources: CardSources, owned: Owned, own: Collection
) -> dict[str, list[dict[str, Any]]]:
    """Updates of decks, and of cards from installed card packs.

    The cards of a deck are updated with the deck, so only the deck is listed. Reads image files
    to find local changes; run it outside the event loop.
    """
    decks: list[LibraryUpdate] = []
    cards: list[LibraryUpdate] = []
    for source_id, library in libraries:
        for entry in library.packages:
            if not sources.allows(entry.age_rating) or not owned.state(entry)["update_available"]:
                continue
            if entry.kind == "deck":
                decks += _deck_updates(source_id, entry, own)
            else:
                cards += _card_updates(source_id, entry, own)
    return {
        "decks": [asdict(update) for update in _newest(decks)],
        "cards": [asdict(update) for update in _newest(cards)],
    }
