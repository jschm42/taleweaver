"""Pydantic models of ``card-library.json``, the index of one card repository."""

from __future__ import annotations

from typing import Annotated, Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.engine.cards.models import MAX_EMBER, CardKind, Rarity, RulesVariant
from backend.engine.cards.packages.schema import (
    MANIFEST_NAME,
    MAX_CARDS,
    MAX_ENTRIES,
    AssetPath,
    PackageKind,
)
from backend.services.library_core.paths import SLUG_PATTERN, is_package_path

# Folder below the source's base URL, per package kind.
FOLDERS: dict[str, str] = {"deck": "decks", "cards": "cards"}

ShortText = Annotated[str, StringConstraints(max_length=200)]


class CardSummary(BaseModel):
    """One card of a package, enough for filters and the cost curve."""

    model_config = ConfigDict(extra="ignore")

    name: ShortText
    kind: CardKind
    cost: int = Field(ge=0, le=MAX_EMBER)
    rarity: Rarity = Rarity.COMMON
    count: int = Field(default=1, ge=1, le=10)
    # A card of the base set: part of the deck, but not of the package.
    base: bool = False
    image: Optional[AssetPath] = None
    # Identity of a packed card, to tell which of them a player already has.
    origin_id: Optional[str] = Field(default=None, max_length=64)


class CardLibraryEntry(BaseModel):
    """One package as listed in the index: an unpacked folder in the repository."""

    # Unknown fields are ignored so newer indexes stay readable.
    model_config = ConfigDict(extra="ignore")

    id: str
    kind: PackageKind
    slug: str = Field(pattern=SLUG_PATTERN, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    teaser: str = Field(default="", max_length=500)
    version: str = Field(min_length=1, max_length=32)
    author: ShortText = ""
    language: ShortText = ""
    license: ShortText = ""
    cover: Optional[AssetPath] = None
    format_version: str = Field(default="1.0.0", max_length=32)
    age_rating: Optional[int] = None
    content_warnings: list[str] = Field(default_factory=list)
    size_bytes: int = Field(default=0, ge=0)
    variant: Optional[RulesVariant] = None
    cards: list[CardSummary] = Field(default_factory=list, max_length=MAX_CARDS)
    files: list[str] = Field(min_length=1, max_length=MAX_ENTRIES)

    @property
    def folder(self) -> str:
        return f"{FOLDERS[self.kind]}/{self.slug}"

    @field_validator("id")
    @classmethod
    def _id_is_a_uuid(cls, value: str) -> str:
        return str(UUID(value))

    @field_validator("age_rating", mode="before")
    @classmethod
    def _clean_age_rating(cls, value: Any) -> Optional[int]:
        return normalize_age_rating(value, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def _clean_content_warnings(cls, value: Any) -> list[str]:
        return normalize_content_warnings(value, strict=False)

    @field_validator("files")
    @classmethod
    def _files_are_safe(cls, files: list[str]) -> list[str]:
        unsafe = [path for path in files if not is_package_path(path, MANIFEST_NAME)]
        if unsafe:
            raise ValueError(f"unsafe file path(s): {unsafe[:3]}")
        if MANIFEST_NAME not in files:
            raise ValueError(f"{MANIFEST_NAME} is not listed")
        return list(dict.fromkeys(files))


class CardLibrary(BaseModel):
    """The whole index."""

    name: str = ""
    description: str = ""
    packages: list[CardLibraryEntry] = Field(default_factory=list)
    # Listed entries that are broken or repeat an id.
    skipped: int = 0
