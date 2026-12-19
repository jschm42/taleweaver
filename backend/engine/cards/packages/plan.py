"""Compares a package with a player's collection and says what an import would do."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Optional

from backend.engine.cards.models import (
    CardDefinition,
    DeckEntry,
    DieDefinition,
    RulesVariant,
    default_dice_bag,
)
from backend.engine.cards.packages.content import (
    LoadedCard,
    LoadedPackage,
    card_hash,
    deck_hash,
    file_digest,
)
from backend.engine.cards.packages.export import exported_cover
from backend.engine.cards.packages.schema import PackageDeck, PackageError
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck

_MAX_ID = 64


class Status(StrEnum):
    NEW = "new"
    SAME = "same"
    UPDATE = "update"
    CONFLICT = "conflict"


class Action(StrEnum):
    ADD = "add"
    KEEP = "keep"
    UPDATE = "update"
    COPY = "copy"


_OPTIONS: dict[Status, list[Action]] = {
    Status.NEW: [Action.ADD],
    Status.SAME: [Action.KEEP],
    Status.UPDATE: [Action.UPDATE, Action.KEEP],
    # Edited locally, or the player's own work: never overwritten.
    Status.CONFLICT: [Action.KEEP, Action.COPY],
}


@dataclass
class Collection:
    """What the player already has."""

    catalog: dict[str, CardDefinition]
    cards: dict[str, UserCard]
    decks: list[UserCardDeck]


@dataclass(kw_only=True)
class PlannedItem:
    status: Status
    default: Action
    current_release: Optional[str] = None

    @property
    def options(self) -> list[Action]:
        return _OPTIONS[self.status]

    def chosen(self, decision: Optional[Action]) -> Action:
        if decision is None:
            return self.default
        if decision not in self.options:
            raise PackageError("Your collection changed in the meantime. Open the file again.")
        return decision


@dataclass(kw_only=True)
class PlannedCard(PlannedItem):
    loaded: LoadedCard
    existing: Optional[UserCard] = None
    # The id an added card or copy gets.
    new_id: str = ""


@dataclass(kw_only=True)
class PlannedDeck(PlannedItem):
    deck: PackageDeck
    existing: Optional[UserCardDeck] = None


@dataclass
class ImportPlan:
    package: LoadedPackage
    cards: list[PlannedCard]
    deck: Optional[PlannedDeck] = None

    def actions(self, decisions: Optional[dict[str, Action]] = None) -> dict[str, Action]:
        """The action per package card id; raises when a decision does not fit the plan."""
        chosen = decisions or {}
        if set(chosen) - {item.loaded.card.id for item in self.cards}:
            raise PackageError("A decision names a card that is not in the package.")
        return {
            item.loaded.card.id: item.chosen(chosen.get(item.loaded.card.id)) for item in self.cards
        }

    def card_ids(self, actions: dict[str, Action]) -> dict[str, str]:
        """Package card id -> collection card id once ``actions`` are carried out."""
        return {
            item.loaded.card.id: (
                item.existing.card_id
                if item.existing and actions[item.loaded.card.id] is not Action.COPY
                else item.new_id
            )
            for item in self.cards
        }


def _release_key(release: Optional[str]) -> Optional[tuple[int, ...]]:
    parts = (release or "").split(".")
    if not all(part.isascii() and part.isdigit() and len(part) <= 9 for part in parts):
        return None
    numbers = [int(part) for part in parts]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def is_older(incoming: str, current: Optional[str]) -> bool:
    new, old = _release_key(incoming), _release_key(current)
    return new is not None and old is not None and new < old


def _compare(
    incoming_hash: str, current_hash: str, source_hash: Optional[str], *, older: bool
) -> tuple[Status, Action]:
    if incoming_hash == current_hash:
        return Status.SAME, Action.KEEP
    if source_hash != current_hash:
        return Status.CONFLICT, Action.KEEP
    return Status.UPDATE, Action.KEEP if older else Action.UPDATE


def free_card_id(wanted: str, taken: set[str]) -> str:
    """``wanted``, or the first free ``wanted_2``, ``wanted_3``, ..."""
    candidate = wanted
    number = 2
    while candidate in taken:
        suffix = f"_{number}"
        candidate = f"{wanted[: _MAX_ID - len(suffix)]}{suffix}"
        number += 1
    return candidate


def deck_entries(deck: PackageDeck, ids: dict[str, str]) -> list[DeckEntry]:
    """The deck list with the ids of this collection."""
    return [
        DeckEntry(card_id=entry.card_id if entry.base else ids[entry.card_id], count=entry.count)
        for entry in deck.cards
    ]


def local_deck_hash(row: UserCardDeck, catalog: dict[str, CardDefinition]) -> str:
    source, card_id, url = exported_cover(row, catalog)
    entries = [DeckEntry.model_validate(entry) for entry in row.cards or []]
    dice = [DieDefinition.model_validate(die) for die in row.dice_bag or []]
    return deck_hash(
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant),
        image_style=row.image_style,
        counts={entry.card_id: entry.count for entry in entries},
        dice=dice or default_dice_bag(),
        cover=(source, file_digest(url) if source == "image" else card_id),
    )


def is_card_edited(row: UserCard, catalog: dict[str, CardDefinition]) -> bool:
    """Whether the player changed an installed card; their own cards count as edited."""
    card = catalog.get(row.card_id)
    return card is None or row.source_hash != card_hash(card, file_digest(card.image_url))


def is_deck_edited(row: UserCardDeck, catalog: dict[str, CardDefinition]) -> bool:
    return row.source_hash != local_deck_hash(row, catalog)


def _incoming_deck_hash(package: LoadedPackage, deck: PackageDeck, ids: dict[str, str]) -> str:
    detail: Optional[str] = None
    if deck.cover_source == "image" and package.cover:
        detail = package.cover.digest
    elif deck.cover_source == "card" and deck.cover_card_id:
        detail = ids[deck.cover_card_id]
    return deck_hash(
        name=package.info.title.strip(),
        description=package.info.description.strip(),
        variant=deck.variant,
        image_style=deck.image_style,
        counts={entry.card_id: entry.count for entry in deck_entries(deck, ids)},
        dice=list(deck.dice_bag),
        cover=(deck.cover_source, detail),
    )


def build_plan(package: LoadedPackage, collection: Collection) -> ImportPlan:
    by_origin = {row.origin_id: row for row in collection.cards.values() if row.origin_id}
    taken = set(collection.catalog) | set(collection.cards)
    cards: list[PlannedCard] = []
    for item in package.cards:
        planned = _plan_card(package, item, by_origin.get(item.origin_id), collection)
        if planned.status in (Status.NEW, Status.CONFLICT):
            planned.new_id = free_card_id(item.card.id, taken)
            taken.add(planned.new_id)
        cards.append(planned)
    plan = ImportPlan(package, cards)
    if package.deck:
        ids = plan.card_ids(plan.actions())
        plan.deck = _plan_deck(package, package.deck, collection, ids)
    return plan


def _plan_card(
    package: LoadedPackage, item: LoadedCard, row: Optional[UserCard], collection: Collection
) -> PlannedCard:
    current = collection.catalog.get(row.card_id) if row else None
    if row is None or current is None:
        return PlannedCard(status=Status.NEW, default=Action.ADD, loaded=item)
    status, default = _compare(
        item.content_hash,
        card_hash(current, file_digest(current.image_url)),
        row.source_hash,
        older=is_older(item.card.version, current.version)
        or is_older(package.info.release, row.source_release),
    )
    return PlannedCard(
        status=status,
        default=default,
        current_release=current.version,
        loaded=item,
        existing=row,
    )


def _plan_deck(
    package: LoadedPackage, deck: PackageDeck, collection: Collection, ids: dict[str, str]
) -> PlannedDeck:
    origin_id = str(package.info.origin_id)
    row = next((item for item in collection.decks if item.origin_id == origin_id), None)
    if row is None:
        return PlannedDeck(status=Status.NEW, default=Action.ADD, deck=deck)
    status, default = _compare(
        _incoming_deck_hash(package, deck, ids),
        local_deck_hash(row, collection.catalog),
        row.source_hash,
        older=is_older(package.info.release, row.source_release),
    )
    return PlannedDeck(
        status=status,
        default=default,
        current_release=row.source_release,
        deck=deck,
        existing=row,
    )
