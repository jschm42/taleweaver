"""One package as the library browser shows it before anything is installed.

Only the manifest is downloaded. The browser loads the artwork straight from the source, like the
covers of the catalog.
"""

from __future__ import annotations

from typing import Any

from backend.engine.cards.models import CardDefinition, DeckDefinition, DeckEntry
from backend.engine.cards.packages.content import PackageOutline
from backend.engine.cards.packages.reader import read_outline
from backend.engine.cards.packages.schema import (
    MANIFEST_NAME,
    MAX_MANIFEST_BYTES,
    PackageDeck,
    PackageError,
)
from backend.engine.cards.validation import validate_deck
from backend.services.card_library.catalog import CardLibraryService
from backend.services.card_library.models import CardLibraryEntry
from backend.services.library_core.bundles import fetch_folder

# Packed cards get their own name space: a player's card may have the same id.
_PACKED = "packed:"


async def load_outline(entry: CardLibraryEntry, service: CardLibraryService) -> PackageOutline:
    """The package's manifest; raises ``LibraryError`` or ``PackageError``."""
    files = await fetch_folder(
        service, entry.folder, [MANIFEST_NAME], limit=MAX_MANIFEST_BYTES, label="manifest"
    )
    outline = read_outline(files[MANIFEST_NAME])
    info = outline.manifest.package
    if str(info.origin_id) != entry.id or outline.manifest.kind != entry.kind:
        raise PackageError("The package does not match its entry in the library.")
    for item, card in zip(outline.cards, outline.manifest.cards, strict=True):
        if card.image:
            item.card.image_url = service.url(entry.folder, card.image)
    if outline.manifest.deck:
        outline.core_picture_urls = {
            card.card_id: service.url(entry.folder, card.image)
            for card in outline.manifest.deck.cards
            if card.base and card.image
        }
    return outline


def outline_view(outline: PackageOutline, catalog: dict[str, CardDefinition]) -> dict[str, Any]:
    """``catalog`` supplies the cards of the base set with the player's artwork.

    Without one, a base card shows the picture the author gave it.
    """
    manifest = outline.manifest
    packed = {item.card.id: item.card for item in outline.cards}
    cards = [_card(card, 1, base=False) for card in packed.values()]
    if manifest.deck:
        cards = [
            _card(
                _core_card(outline, catalog[entry.card_id])
                if entry.base
                else packed[entry.card_id],
                entry.count,
                base=entry.base,
            )
            for entry in manifest.deck.cards
        ]
    return {
        "package": manifest.package.model_dump(mode="json", exclude={"cover"}),
        "cards": cards,
        "deck": _deck(manifest.deck, packed, catalog) if manifest.deck else None,
    }


def _core_card(outline: PackageOutline, card: CardDefinition) -> CardDefinition:
    url = outline.core_picture_urls.get(card.id)
    return card if card.image_url or not url else card.model_copy(update={"image_url": url})


def _card(card: CardDefinition, count: int, *, base: bool) -> dict[str, Any]:
    return {"definition": card.model_dump(mode="json"), "count": count, "base": base}


def _deck(
    deck: PackageDeck, packed: dict[str, CardDefinition], catalog: dict[str, CardDefinition]
) -> dict[str, Any]:
    cards = {_PACKED + card_id: card for card_id, card in packed.items()}
    definition = DeckDefinition(
        id="library",
        name="library",
        variant=deck.variant,
        cards=[
            DeckEntry(
                card_id=entry.card_id if entry.base else _PACKED + entry.card_id,
                count=entry.count,
            )
            for entry in deck.cards
        ],
    )
    return {
        "variant": deck.variant.value,
        "validation": validate_deck(definition, {**catalog, **cards}).model_dump(),
    }
