"""A hand-written package source: one JSON file with own cards and any number of decks.

``scripts/card_workshop.py`` checks, simulates and packs it. The file is stricter than a package:
unknown keys are errors, so a typo never disappears silently.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_content import CardContent, CardContentError, card_from_content
from backend.engine.cards.models import (
    AbilityBlock,
    AiStyle,
    CardDefinition,
    DeckDefinition,
    DeckEntry,
    RulesVariant,
)
from backend.engine.cards.packages.content import (
    LoadedCard,
    LoadedPackage,
    PackageImage,
    checked_image,
)
from backend.engine.cards.packages.schema import (
    MAX_CARDS,
    CardId,
    PackageDeck,
    PackageDeckEntry,
    PackageError,
    PackageInfo,
    PackageMeta,
)

_STRICT = ConfigDict(extra="forbid")


class SourcePackage(PackageMeta):
    """Describes the card pack and is the default for the credits of cards and decks."""

    model_config = _STRICT

    title: str = Field(min_length=1, max_length=120)
    origin_id: Optional[UUID] = None
    cover: Optional[str] = None


class SourceCard(CardContent):
    model_config = _STRICT

    id: CardId
    origin_id: Optional[UUID] = None
    # A picture next to the source file.
    image: Optional[str] = None


class SourceDeck(BaseModel):
    model_config = _STRICT

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    variant: RulesVariant
    cards: dict[CardId, Annotated[int, Field(ge=1, le=10)]] = Field(min_length=1, max_length=60)
    # How the AI plays the deck in simulations.
    play_style: AiStyle = AiStyle.AGGRESSIVE
    image_style: Optional[str] = Field(default=None, max_length=200)
    cover: Optional[str] = None
    cover_card: Optional[CardId] = None
    origin_id: Optional[UUID] = None


class PackageSource(BaseModel):
    model_config = _STRICT

    package: SourcePackage
    cards: list[SourceCard] = Field(default_factory=list, max_length=MAX_CARDS)
    decks: list[SourceDeck] = Field(default_factory=list, max_length=20)


def _problem(exc: ValidationError) -> str:
    lines = []
    for error in exc.errors():
        place = ".".join(str(part) for part in error["loc"])
        lines.append(f"{place}: {error['msg']}")
    return "\n".join(lines)


def _forbid_unknown_ability_keys(raw: Any) -> None:
    """``AbilityBlock`` ignores unknown keys, because packages may be newer than the server."""
    cards = raw.get("cards") if isinstance(raw, dict) else None
    for card in cards if isinstance(cards, list) else []:
        abilities = card.get("abilities") if isinstance(card, dict) else None
        for ability in abilities if isinstance(abilities, list) else []:
            unknown = set(ability) - set(AbilityBlock.model_fields) if ability else set()
            if unknown:
                names = ", ".join(sorted(unknown))
                raise PackageError(f"Card {card.get('id')}: unknown ability key(s) {names}")


def parse_source(raw: Any) -> PackageSource:
    _forbid_unknown_ability_keys(raw)
    try:
        source = PackageSource.model_validate(raw)
    except ValidationError as exc:
        raise PackageError(_problem(exc)) from exc
    ids = [card.id for card in source.cards]
    for card_id in ids:
        if ids.count(card_id) > 1:
            raise PackageError(f"Card {card_id} is defined twice.")
        if card_id in BASE_SET_CARDS:
            raise PackageError(f"Card {card_id} has the id of a base card. Choose another one.")
    return source


def assign_origin_ids(source: PackageSource) -> bool:
    """Gives everything its lasting identity, so a later version updates the installed one."""
    changed = False
    items: list[SourcePackage | SourceCard | SourceDeck]
    items = [source.package, *source.cards, *source.decks]
    for item in items:
        if item.origin_id is None:
            item.origin_id = uuid4()
            changed = True
    return changed


def source_cards(source: PackageSource) -> dict[str, CardDefinition]:
    """The own cards; credits that a card does not name come from the package."""
    package = source.package
    cards = {}
    for entry in source.cards:
        content = entry.model_copy(
            update={
                "author": entry.author or package.author,
                "copyright": entry.copyright or package.copyright,
                "license": entry.license or package.license,
                "license_url": entry.license_url or package.license_url,
            }
        )
        try:
            cards[entry.id] = card_from_content(content, entry.id)
        except CardContentError as exc:
            raise PackageError(f"Card {entry.id}: {exc}") from exc
    return cards


def deck_definition(deck: SourceDeck) -> DeckDefinition:
    return DeckDefinition(
        id=deck.name,
        name=deck.name,
        description=deck.description,
        variant=deck.variant,
        style=deck.play_style.value,
        cards=[DeckEntry(card_id=card_id, count=n) for card_id, n in deck.cards.items()],
    )


def _image(folder: Path, name: Optional[str], label: str) -> Optional[PackageImage]:
    if not name:
        return None
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise PackageError(f"{label}: images must lie next to the source file.")
    if not path.is_file():
        raise PackageError(f"{label}: image '{name}' not found.")
    return checked_image(path.read_bytes(), label)


def _loaded_cards(source: PackageSource, folder: Path) -> dict[str, LoadedCard]:
    definitions = source_cards(source)
    return {
        entry.id: LoadedCard(
            str(entry.origin_id), definitions[entry.id], _image(folder, entry.image, entry.id)
        )
        for entry in source.cards
    }


def _info(source: PackageSource, origin_id: Optional[UUID], **texts: str) -> PackageInfo:
    fields = source.package.model_dump(exclude={"origin_id", "cover"})
    return PackageInfo.model_validate({**fields, **texts, "origin_id": origin_id})


def cards_to_package(source: PackageSource, folder: Path) -> LoadedPackage:
    """All own cards as one card pack."""
    if not source.cards:
        raise PackageError("The source has no own cards to pack.")
    return LoadedPackage(
        kind="cards",
        info=_info(source, source.package.origin_id),
        cards=list(_loaded_cards(source, folder).values()),
        cover=_image(folder, source.package.cover, "Cover"),
    )


def deck_to_package(source: PackageSource, deck: SourceDeck, folder: Path) -> LoadedPackage:
    """One deck with the own cards it uses."""
    own = _loaded_cards(source, folder)
    unknown = [card_id for card_id in deck.cards if card_id not in own | BASE_SET_CARDS]
    if unknown:
        raise PackageError(f"{deck.name}: unknown card(s) {', '.join(unknown)}")
    if deck.cover_card and (deck.cover_card not in own or deck.cover_card not in deck.cards):
        raise PackageError(f"{deck.name}: cover_card must be an own card of the deck.")
    cover = _image(folder, deck.cover, f"{deck.name} cover")
    return LoadedPackage(
        kind="deck",
        info=_info(source, deck.origin_id, title=deck.name, description=deck.description),
        cards=[own[card_id] for card_id in deck.cards if card_id in own],
        deck=PackageDeck(
            variant=deck.variant,
            image_style=deck.image_style,
            cards=[
                PackageDeckEntry(card_id=card_id, count=n, base=card_id not in own)
                for card_id, n in deck.cards.items()
            ],
            cover_source="image" if cover else "card" if deck.cover_card else "auto",
            cover_card_id=deck.cover_card,
        ),
        cover=cover,
    )
