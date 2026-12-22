"""Builds packages from a player's collection.

Cards and decks get their ``origin_id`` here, on the first export. The caller commits it, so a
later export of the same work carries the same identity. The content of every exported version is
remembered as a hash: a version that was shared never stands for something else later. Originals
of others pass through unchanged; whatever was changed is exported as a work of its own.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from typing import Optional

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.deck_cover import CoverSource, deck_cover
from backend.engine.cards.models import (
    CardDefinition,
    DeckEntry,
    RulesVariant,
)
from backend.engine.cards.packages.content import (
    LoadedCard,
    LoadedPackage,
    release_hash,
    stored_image,
)
from backend.engine.cards.packages.core_pictures import exported_pictures
from backend.engine.cards.packages.provenance import (
    CardState,
    as_released,
    card_status,
    detach_card,
    detach_deck,
)
from backend.engine.cards.packages.releases import is_raised, next_version
from backend.engine.cards.packages.schema import (
    MAX_CARDS,
    PackageDeck,
    PackageDeckEntry,
    PackageError,
    PackageInfo,
    PackageMeta,
    ReleaseConflictError,
)
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck


def _identity(row: UserCard | UserCardDeck) -> str:
    if not row.origin_id:
        row.origin_id = str(uuid.uuid4())
    return row.origin_id


@dataclass
class _Release:
    """Freezes the exported versions; ``raise_versions`` moves changed works to the next one."""

    author: str
    raise_versions: bool = False
    changed: list[str] = field(default_factory=list)

    def version(
        self, row: UserCard | UserCardDeck, name: str, version: str, content: str
    ) -> Optional[str]:
        """The version to export ``content`` as; None when the player has to raise it."""
        released = row.released_version
        if not released or row.released_hash == content or is_raised(version, released):
            return version
        if self.raise_versions:
            return next_version(released)
        self.changed.append(f"{name} ({released})")
        return None

    def card(self, row: UserCard, card: CardDefinition) -> LoadedCard:
        image = stored_image(card.image_url, card.name)
        loaded = LoadedCard(_identity(row), card, image)
        version = self.version(row, card.name, card.version, loaded.content_hash)
        if version is None:
            return loaded
        if version != card.version:
            loaded = replace(loaded, card=card.model_copy(update={"version": version}))
            row.definition = {**(row.definition or {}), "version": version}
        row.released_version, row.released_hash = version, loaded.content_hash
        return loaded

    def finish(self) -> None:
        if self.changed:
            raise ReleaseConflictError(self.changed)


def _own_card(
    card_id: str, catalog: dict[str, CardDefinition], rows: dict[str, UserCard], release: _Release
) -> LoadedCard:
    if card_id in BASE_SET_CARDS:
        raise PackageError("Base set cards cannot be exported. Every server has them already.")
    if card_id not in catalog or card_id not in rows:
        raise PackageError(f"Card {card_id} was not found in your collection.")
    card, row = catalog[card_id], rows[card_id]
    status = card_status(row, card)
    if status.state is CardState.ORIGINAL:
        image = None if status.art_editable else stored_image(card.image_url, card.name)
        return LoadedCard(str(row.origin_id), as_released(row, card), image)
    if status.state is CardState.MODIFIED:
        card = detach_card(row, card, release.author or None)
    return release.card(row, card)


def cards_package(
    card_ids: list[str],
    catalog: dict[str, CardDefinition],
    rows: dict[str, UserCard],
    meta: PackageMeta,
    *,
    username: str = "",
    raise_versions: bool = False,
) -> LoadedPackage:
    """The given own cards as one package; a single card names it when no title is set."""
    release = _Release(username, raise_versions)
    cards = [_own_card(card_id, catalog, rows, release) for card_id in dict.fromkeys(card_ids)]
    release.finish()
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

    Personal pictures stay with the player. Only the picture of a base card they picked as the
    cover goes along, as the deck's own image.
    """
    entries = [DeckEntry.model_validate(entry) for entry in row.cards or []]
    picked = row.cover_card_id if row.cover_card_id in BASE_SET_CARDS else None
    catalog = {
        entry.card_id: card.model_copy(update={"image_url": None})
        if card.personal_art and card.id != picked
        else card
        for entry in entries
        if (card := catalog.get(entry.card_id))
    }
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
    *,
    deck_content: str,
    username: str = "",
    raise_versions: bool = False,
    is_original: bool = False,
    core_rows: Optional[dict[str, UserCard]] = None,
) -> LoadedPackage:
    """One deck with its cover and every card that is not in the base set.

    ``core_rows`` hold the player's pictures of core cards, which go along with the deck.

    ``is_original``: an installed deck the player did not change keeps the release and credits
    of its author, unless one of its cards is no original any more.
    """
    entries = [DeckEntry.model_validate(entry) for entry in row.cards or []]
    if not entries:
        raise PackageError("Add cards to the deck before exporting it.")
    own_ids = [entry.card_id for entry in entries if entry.card_id not in BASE_SET_CARDS]
    source, cover_card_id, cover_url = exported_cover(row, catalog)
    deck = PackageDeck(
        variant=RulesVariant(row.variant),
        image_style=row.image_style,
        cards=[
            PackageDeckEntry(
                card_id=entry.card_id, count=entry.count, base=entry.card_id in BASE_SET_CARDS
            )
            for entry in entries
        ],
        cover_source=source,
        cover_card_id=cover_card_id,
    )
    release = _Release(username, raise_versions)
    cards = [_own_card(card_id, catalog, rows, release) for card_id in own_ids]
    is_original = is_original and all(rows[card_id].source_hash for card_id in own_ids)
    if row.source_hash and not is_original:
        detach_deck(row, username)
    credits = row.credits or {}
    fields = {**meta.model_dump(), "based_on": credits.get("based_on")}
    if is_original:
        fields |= {**credits, "release": row.source_release}
    fields |= {"title": row.name, "description": row.description or "", "origin_id": _identity(row)}
    package = LoadedPackage(
        kind="deck",
        info=PackageInfo(**fields),
        cards=cards,
        deck=deck,
        cover=stored_image(cover_url, "Deck cover"),
        core_pictures=exported_pictures(
            [entry.card_id for entry in entries if entry.card_id in BASE_SET_CARDS],
            core_rows or {},
            installed_as=row.origin_id if is_original else None,
        ),
    )
    if not is_original:
        _release_deck(row, package, release, deck_content)
    release.finish()
    return package


def _release_deck(
    row: UserCardDeck, package: LoadedPackage, release: _Release, deck_content: str
) -> None:
    content = release_hash(package, deck_content)
    version = release.version(row, row.name, package.info.release, content)
    if version is None:
        return
    package.info.release = version
    row.released_version, row.released_hash = version, content
