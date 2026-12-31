"""Pydantic models for the adventure library: the remote ``library.json`` and its API view."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.core.adventure_format import is_deprecated_version
from backend.core.banner_text import normalize_banner_text
from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.services.library_core.paths import ASSETS_DIR, SLUG_PATTERN, is_package_path
from backend.services.library_core.versions import (
    is_newer_version,
    is_version_at_least,
    version_tuple,
)

__all__ = [
    "ASSETS_DIR",
    "BLUEPRINT_NAME",
    "SLUG_PATTERN",
    "AdventureLibrary",
    "LibraryEntry",
    "LibraryItemView",
    "is_newer_version",
    "is_safe_member_path",
    "is_version_at_least",
    "version_tuple",
]

BLUEPRINT_NAME = "adventure.adv"


def is_safe_member_path(path: str) -> bool:
    """True for ``adventure.adv`` and plain relative paths below ``assets/``."""
    return is_package_path(path, BLUEPRINT_NAME)


class LibraryEntry(BaseModel):
    """One adventure as listed in ``library.json``: an unpacked directory in the repo."""

    # Unknown fields are ignored so newer indexes stay readable.
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, description="adventure.origin_id (UUID), primary key")
    slug: str = Field(pattern=SLUG_PATTERN, max_length=64)
    title: str = Field(min_length=1)
    teaser: str = ""
    version: str = Field(min_length=1)
    author: str = ""
    language: str = ""
    license: str = ""
    cover: str | None = None
    size_bytes: int = Field(default=0, ge=0)
    # No longer up to the current standard; still installable, hidden by default in the UI.
    deprecated: bool = False
    # Manifest format version of adventure.adv. Read from the file header when the index
    # does not list it; below DEPRECATED_BELOW_VERSION the entry counts as deprecated.
    format_version: str | None = Field(default=None, max_length=32)
    age_rating: int | None = None
    content_warnings: list[str] = Field(default_factory=list)
    # Short note on the corner ribbon of the card, e.g. "In development".
    banner_text: str | None = None
    files: list[str] = Field(min_length=1)

    @field_validator("age_rating", mode="before")
    @classmethod
    def _clean_age_rating(cls, value: Any) -> int | None:
        return normalize_age_rating(value, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def _clean_content_warnings(cls, value: Any) -> list[str]:
        return normalize_content_warnings(value, strict=False)

    @field_validator("banner_text", mode="before")
    @classmethod
    def _clean_banner_text(cls, value: Any) -> str | None:
        return normalize_banner_text(value)

    @model_validator(mode="after")
    def _old_format_is_deprecated(self) -> LibraryEntry:
        if not self.deprecated and is_deprecated_version(self.format_version):
            self.deprecated = True
        return self

    @field_validator("files")
    @classmethod
    def _files_are_safe(cls, files: list[str]) -> list[str]:
        unsafe = [path for path in files if not is_safe_member_path(path)]
        if unsafe:
            raise ValueError(f"unsafe file path(s): {unsafe[:3]}")
        if BLUEPRINT_NAME not in files:
            raise ValueError(f"{BLUEPRINT_NAME} is not listed")
        return files

    @field_validator("cover")
    @classmethod
    def _cover_is_safe(cls, cover: str | None) -> str | None:
        return cover if cover and is_safe_member_path(cover) else None


class AdventureLibrary(BaseModel):
    """The whole ``library.json`` document."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # ``schema`` would shadow a BaseModel attribute.
    schema_: int = Field(alias="schema")
    # Optional display data of the source itself (library format, schema 1).
    name: str = ""
    description: str = ""
    adventures: list[LibraryEntry] = Field(default_factory=list)


class LibraryItemView(BaseModel):
    """A library entry merged with the caller's install state (API view)."""

    entry: LibraryEntry
    cover_url: str | None = None
    installed_version: str | None = None
    update_available: bool = False
