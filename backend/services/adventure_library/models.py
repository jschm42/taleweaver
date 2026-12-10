"""Pydantic models for the adventure library: the remote ``library.json`` and its API view."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.core.adventure_format import is_deprecated_version
from backend.core.content_rating import normalize_age_rating, normalize_content_warnings

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
BLUEPRINT_NAME = "adventure.adv"
ASSETS_DIR = "assets"

_LEADING_NUMBER = re.compile(r"^\d+")
# Characters that would change the meaning of a URL path segment or a zip member name.
_FORBIDDEN_PATH_CHARS = frozenset("\\:?#%")


def is_safe_member_path(path: str) -> bool:
    """True for ``adventure.adv`` and plain relative paths below ``assets/``.

    The index is remote data, so every listed path is checked before it is turned into
    a URL or a zip member name (CWE-22): no absolute paths, no ``..``, no backslashes,
    and nothing outside the two locations an ``.adz`` bundle may contain.
    """
    if not path or any(char in _FORBIDDEN_PATH_CHARS for char in path):
        return False
    # Split by hand: PurePosixPath would silently drop "." and empty segments.
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    return path == BLUEPRINT_NAME or (len(parts) > 1 and parts[0] == ASSETS_DIR)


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
    files: list[str] = Field(min_length=1)

    @field_validator("age_rating", mode="before")
    @classmethod
    def _clean_age_rating(cls, value: Any) -> int | None:
        return normalize_age_rating(value, strict=False)

    @field_validator("content_warnings", mode="before")
    @classmethod
    def _clean_content_warnings(cls, value: Any) -> list[str]:
        return normalize_content_warnings(value, strict=False)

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


def version_tuple(value: str) -> tuple[int, ...]:
    """Parse a dotted version into integers, ignoring non-numeric suffixes.

    ``"0.7.0-beta"`` -> ``(0, 7, 0)``; ``"1.2rc1"`` -> ``(1, 2)``; garbage -> ``(0,)``.
    """
    parts: list[int] = []
    for segment in (value or "").strip().split("."):
        match = _LEADING_NUMBER.match(segment)
        if not match:
            break
        parts.append(int(match.group()))
        if match.end() != len(segment):
            break
    return tuple(parts) if parts else (0,)


def _padded(parts: tuple[int, ...], length: int) -> tuple[int, ...]:
    return parts + (0,) * (length - len(parts))


def is_version_at_least(current: str, required: str) -> bool:
    """Return True when ``current`` >= ``required`` (missing components count as 0)."""
    current_parts = version_tuple(current)
    required_parts = version_tuple(required)
    length = max(len(current_parts), len(required_parts))
    return _padded(current_parts, length) >= _padded(required_parts, length)


def is_newer_version(available: str, installed: str | None) -> bool:
    """True when ``available`` is a strictly higher version than an installed ``installed``.

    Nothing installed (``None``) is not an update.
    """
    if installed is None:
        return False
    return available != installed and is_version_at_least(available, installed)
