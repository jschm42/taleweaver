"""Manifest of a Talewyrd package (``talewyrd.json``) and the limits of the format."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from backend.core.content_credits import LICENSE_URL_PATTERN
from backend.engine.cards.deck_cover import CoverSource
from backend.engine.cards.models import BasedOn, RulesVariant

FORMAT_NAME = "TalewyrdPackage"
FORMAT_VERSION = "1.3.0"
MANIFEST_NAME = "talewyrd.json"
SUFFIXES: dict[str, str] = {"cards": ".cardz", "deck": ".deckz"}

MAX_PACKAGE_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
MAX_ENTRIES = 250
MAX_CARDS = 200

PackageKind = Literal["cards", "deck"]
CardId = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9_]{0,63}$")]
AssetPath = Annotated[str, StringConstraints(pattern=r"^assets/[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]


class PackageError(ValueError):
    """The package cannot be read or written; the message is shown to the player."""


class ReleaseConflictError(PackageError):
    """Works that changed since the version they carry was shared; ``names`` says which."""

    def __init__(self, names: list[str]) -> None:
        self.names = names
        super().__init__(
            f"Changed since the last release: {', '.join(names)}. "
            "A changed work needs a higher version."
        )


class PackageMeta(BaseModel):
    """What the exporting player says about the package."""

    title: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=500)
    release: str = Field(default="1.0.0", min_length=1, max_length=32)
    author: str = Field(default="", max_length=120)
    copyright: str = Field(default="", max_length=200)
    license: str = Field(default="", max_length=100)
    license_url: str = Field(default="", max_length=500, pattern=LICENSE_URL_PATTERN)
    language: str = Field(default="en", max_length=16)
    age_rating: Optional[int] = Field(default=None, ge=0, le=18)
    content_warnings: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        default_factory=list, max_length=20
    )


class PackageInfo(PackageMeta):
    origin_id: UUID
    cover: Optional[AssetPath] = None
    # Of a deck; a card carries it in its definition.
    based_on: Optional[BasedOn] = None


class PackageCard(BaseModel):
    origin_id: UUID
    image: Optional[AssetPath] = None
    definition: dict[str, Any]


class PackageCardIdentity(BaseModel):
    """The part of a card definition that is checked before its content."""

    id: CardId


class PackageDeckEntry(BaseModel):
    card_id: CardId
    count: int = Field(ge=1, le=10)
    # A card of the server's base set, which is never packed.
    base: bool = False
    # The author's picture of a base card; packed cards have theirs in ``PackageCard``.
    image: Optional[AssetPath] = None


class PackageDeck(BaseModel):
    variant: RulesVariant = RulesVariant.STANDARD
    image_style: Optional[str] = Field(default=None, max_length=200)
    cards: list[PackageDeckEntry] = Field(min_length=1, max_length=60)
    cover_source: CoverSource = "auto"
    cover_card_id: Optional[CardId] = None


class PackageManifest(BaseModel):
    format: Literal["TalewyrdPackage"] = "TalewyrdPackage"
    version: str = FORMAT_VERSION
    kind: PackageKind
    package: PackageInfo
    cards: list[PackageCard] = Field(default_factory=list, max_length=MAX_CARDS)
    deck: Optional[PackageDeck] = None
