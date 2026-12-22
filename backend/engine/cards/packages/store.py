"""Carries out an import plan: new image files, then one database transaction."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

import uuid6
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.cards.art import deck_art_dir, remove_card_art
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.models import BasedOn, CardDefinition
from backend.engine.cards.packages.content import PackageImage
from backend.engine.cards.packages.core_pictures import ART_SOURCE_KEY, art_source
from backend.engine.cards.packages.plan import (
    Action,
    Collection,
    ImportPlan,
    PlannedCard,
    PlannedDeck,
    Status,
    deck_entries,
    local_deck_hash,
)
from backend.engine.cards.packages.provenance import has_personal_art
from backend.engine.cards.packages.releases import is_older
from backend.engine.cards.packages.schema import PackageInfo
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    kept: int = 0
    # Core cards that got their picture from the file.
    pictures: int = 0
    deck_id: Optional[str] = None
    deck_action: Optional[Action] = None


@dataclass
class _Files:
    """Image files of one import: new ones go when it fails, replaced ones when it succeeds."""

    user_id: str
    new: list[str] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)

    def store(self, image: Optional[PackageImage]) -> Optional[str]:
        if image is None:
            return None
        name = f"{uuid.uuid4().hex}.{image.ext}"
        path = assert_within_data_dir(os.path.join(deck_art_dir(self.user_id), name))
        with open(path, "wb") as handle:
            handle.write(image.data)
        url = local_path_to_data_url(path)
        self.new.append(url)
        return url

    def replace(self, old: Optional[str], image: Optional[PackageImage]) -> Optional[str]:
        if old:
            self.replaced.append(old)
        return self.store(image)

    def clean_up(self, *, success: bool) -> None:
        for url in self.replaced if success else self.new:
            remove_card_art(self.user_id, url)


async def load_collection(
    db: AsyncSession, user_id: str, catalog: dict[str, CardDefinition]
) -> Collection:
    """The player's own cards and decks; ``catalog`` also holds the base set."""
    cards = await db.execute(select(UserCard).where(UserCard.user_id == user_id))
    decks = await db.execute(select(UserCardDeck).where(UserCardDeck.user_id == user_id))
    own: dict[str, UserCard] = {}
    core: dict[str, UserCard] = {}
    for row in cards.scalars():
        (core if row.origin == "base" else own)[row.card_id] = row
    return Collection(catalog, own, list(decks.scalars()), core)


async def carry_out(
    db: AsyncSession,
    user_id: str,
    plan: ImportPlan,
    collection: Collection,
    *,
    decisions: Optional[dict[str, Action]] = None,
    deck_decision: Optional[Action] = None,
) -> ImportResult:
    """Writes the package into the collection and commits."""
    actions = plan.actions(decisions)
    result = _counted(list(actions.values()))
    files = _Files(user_id)
    catalog = dict(collection.catalog)
    try:
        for item in plan.cards:
            action = actions[item.loaded.card.id]
            card = _write_card(db, files, plan.package.info, item, action, catalog)
            if card:
                catalog[card.id] = card
        if plan.deck:
            result.deck_action = plan.deck.chosen(deck_decision)
            ids = plan.card_ids(actions)
            row = _write_deck(db, files, plan, plan.deck, result.deck_action, ids, catalog)
            result.deck_id = row.id
        for card_id in plan.core_pictures:
            _write_core_picture(db, files, plan, card_id, collection.core.get(card_id))
        result.pictures = len(plan.core_pictures)
        await db.commit()
    except BaseException:
        await db.rollback()
        files.clean_up(success=False)
        raise
    files.clean_up(success=True)
    return result


def _counted(actions: list[Action]) -> ImportResult:
    return ImportResult(
        added=actions.count(Action.ADD) + actions.count(Action.COPY),
        updated=actions.count(Action.UPDATE),
        kept=actions.count(Action.KEEP),
    )


def _confirm_release(item: PlannedCard | PlannedDeck, info: PackageInfo) -> None:
    """An unchanged part of a newer release counts as that release, so no update stays open."""
    row = item.existing
    if row is None or not row.source_hash or item.status is not Status.SAME:
        return
    if not is_older(info.release, row.source_release):
        row.source_release = info.release


def _write_card(
    db: AsyncSession,
    files: _Files,
    info: PackageInfo,
    item: PlannedCard,
    action: Action,
    catalog: dict[str, CardDefinition],
) -> Optional[CardDefinition]:
    """Adds or updates one card; None when the player's card stays as it is."""
    if action is Action.KEEP:
        _confirm_release(item, info)
        return None
    origin = item.loaded.card.origin
    keeps_art = False
    if action is Action.UPDATE and item.existing:
        row = item.existing
        origin = row.origin
        keeps_art = item.loaded.image is None and has_personal_art(row, catalog[row.card_id])
        url = row.image_url if keeps_art else files.replace(row.image_url, item.loaded.image)
    else:
        row = UserCard(id=str(uuid6.uuid7()), user_id=files.user_id, card_id=item.new_id)
        db.add(row)
        url = files.store(item.loaded.image)
    card = item.loaded.card.model_copy(
        deep=True,
        update={"id": row.card_id, "origin": origin, "image_url": url, "personal_art": keeps_art},
    )
    if action is Action.COPY:
        card.based_on = BasedOn(
            name=card.name,
            author=card.author,
            version=card.version,
            origin_id=item.loaded.origin_id,
        )
    row.set_label = card.set_id
    row.definition = card.model_dump(mode="json", exclude={"image_url"})
    row.origin = origin
    row.image_style = card.image_style
    row.image_url = url
    if action is not Action.COPY:
        # A copy next to the player's version is a work of its own.
        row.origin_id = item.loaded.origin_id
        row.source_release = info.release
        row.source_hash = item.loaded.content_hash
    return card


def _write_core_picture(
    db: AsyncSession, files: _Files, plan: ImportPlan, card_id: str, row: Optional[UserCard]
) -> None:
    """Shows the core card with the picture from the file."""
    image = plan.package.core_pictures[card_id]
    if row is None:
        row = UserCard(
            id=str(uuid6.uuid7()),
            user_id=files.user_id,
            card_id=card_id,
            set_label=BASE_SET_CARDS[card_id].set_id,
            origin="base",
        )
        db.add(row)
    row.image_url = files.replace(row.image_url, image)
    row.definition = {**(row.definition or {}), ART_SOURCE_KEY: art_source(plan.package, image)}


def _credits(info: PackageInfo) -> dict[str, Any]:
    fields = {"author", "copyright", "license", "license_url", "based_on", "age_rating"}
    return info.model_dump(include=fields, exclude_none=True)


def _write_deck(
    db: AsyncSession,
    files: _Files,
    plan: ImportPlan,
    planned: PlannedDeck,
    action: Action,
    ids: dict[str, str],
    catalog: dict[str, CardDefinition],
) -> UserCardDeck:
    if action is Action.KEEP and planned.existing:
        _confirm_release(planned, plan.package.info)
        return planned.existing
    info, deck = plan.package.info, planned.deck
    own_cover = plan.package.cover if deck.cover_source == "image" else None
    if action is Action.UPDATE and planned.existing:
        row = planned.existing
        row.cover_image_url = files.replace(row.cover_image_url, own_cover)
    else:
        row = UserCardDeck(id=str(uuid6.uuid7()), user_id=files.user_id)
        db.add(row)
        row.cover_image_url = files.store(own_cover)
    row.name = info.title.strip()
    row.description = info.description.strip()
    row.variant = deck.variant.value
    row.image_style = deck.image_style
    row.cards = [entry.model_dump() for entry in deck_entries(deck, ids)]
    row.cover_card_id = ids.get(deck.cover_card_id or "") if deck.cover_source == "card" else None
    row.credits = _credits(info)
    if action is not Action.COPY:
        row.origin_id = str(info.origin_id)
        row.source_release = info.release
        row.source_hash = local_deck_hash(row, catalog)
    return row
