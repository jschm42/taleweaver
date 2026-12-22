"""Reads and checks a ``.cardz`` / ``.deckz`` archive. Nothing is written to disk."""

from __future__ import annotations

import io
import json
import os
import zipfile

from pydantic import BaseModel, ValidationError

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_content import CardContent, CardContentError, card_from_content
from backend.engine.cards.models import CardDefinition
from backend.engine.cards.packages.content import (
    LoadedCard,
    LoadedPackage,
    PackageImage,
    PackageOutline,
    checked_image,
)
from backend.engine.cards.packages.schema import (
    FORMAT_NAME,
    FORMAT_VERSION,
    MANIFEST_NAME,
    MAX_ENTRIES,
    MAX_IMAGE_BYTES,
    MAX_MANIFEST_BYTES,
    MAX_PACKAGE_BYTES,
    MAX_UNPACKED_BYTES,
    SUFFIXES,
    PackageCard,
    PackageCardIdentity,
    PackageDeck,
    PackageError,
    PackageKind,
    PackageManifest,
)


class _Archive:
    """Reads entries by exact name and counts the unpacked bytes, whatever the headers claim."""

    def __init__(self, zip_file: zipfile.ZipFile) -> None:
        names = [info.filename for info in zip_file.infolist()]
        if len(names) > MAX_ENTRIES:
            raise PackageError(f"The package has more than {MAX_ENTRIES} files.")
        if len(set(names)) != len(names):
            raise PackageError("The package contains the same file twice.")
        self._zip = zip_file
        self._names = set(names)
        self._left = MAX_UNPACKED_BYTES

    def read(self, name: str, limit: int) -> bytes:
        if name not in self._names:
            raise PackageError(f"The package has no file '{name}'.")
        limit = min(limit, self._left)
        with self._zip.open(name) as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise PackageError(f"'{name}' is too large.")
        self._left -= len(data)
        return data


def read_package(data: bytes, filename: str = "") -> LoadedPackage:
    """The checked content of a package; raises ``PackageError`` with a message for the player."""
    if not data or len(data) > MAX_PACKAGE_BYTES:
        raise PackageError("The package must be a file of at most 50 MB.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zip_file:
            return _read(_Archive(zip_file), filename)
    except PackageError:
        raise
    except Exception as exc:
        # Damaged or encrypted archives raise zipfile, zlib, runtime and I/O errors.
        raise PackageError("The file is not a readable Talewyrd package.") from exc


def read_outline(raw: bytes) -> PackageOutline:
    """The checked content of a ``talewyrd.json`` alone, for showing a package undownloaded."""
    manifest, _ = _manifest(raw)
    _check_structure(manifest)
    cards = [LoadedCard(str(entry.origin_id), _definition(entry)) for entry in manifest.cards]
    _check_content(manifest, cards)
    return PackageOutline(manifest, cards)


def _check_content(manifest: PackageManifest, cards: list[LoadedCard]) -> None:
    _check_unique(cards)
    if manifest.deck:
        _check_deck(manifest.deck, {item.card.id for item in cards})


def _read(archive: _Archive, filename: str) -> LoadedPackage:
    manifest, warnings = _manifest(archive.read(MANIFEST_NAME, MAX_MANIFEST_BYTES))
    _check_suffix(filename, manifest.kind)
    _check_structure(manifest)
    cards = [_card(archive, entry) for entry in manifest.cards]
    _check_content(manifest, cards)
    cover = None
    if manifest.package.cover:
        cover = _image(archive, manifest.package.cover, "Cover")
    if manifest.deck and manifest.deck.cover_source == "image" and cover is None:
        raise PackageError("The deck's own cover image is missing.")
    core_pictures = {
        entry.card_id: _image(archive, entry.image, f"Card {entry.card_id}")
        for entry in (manifest.deck.cards if manifest.deck else [])
        if entry.base and entry.image
    }
    return LoadedPackage(
        kind=manifest.kind,
        info=manifest.package,
        cards=cards,
        deck=manifest.deck,
        cover=cover,
        warnings=warnings,
        core_pictures=core_pictures,
    )


def _manifest(raw: bytes) -> tuple[PackageManifest, list[str]]:
    try:
        content = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise PackageError(f"{MANIFEST_NAME} is not valid JSON.") from exc
    if not isinstance(content, dict) or content.get("format") != FORMAT_NAME:
        raise PackageError("The file is not a Talewyrd package.")
    warnings = _check_version(str(content.get("version") or ""))
    try:
        return PackageManifest.model_validate(content), warnings
    except ValidationError as exc:
        raise PackageError(f"{MANIFEST_NAME}: {_first_error(exc)}") from exc


def _check_version(version: str) -> list[str]:
    parts = version.split(".")
    if not all(part.isascii() and part.isdigit() and len(part) <= 4 for part in parts):
        raise PackageError("The package names no valid format version.")
    major, minor = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    own_major, own_minor = (int(part) for part in FORMAT_VERSION.split(".")[:2])
    if major > own_major:
        raise PackageError(
            f"The package uses format version {version}. Update TaleWeaver to import it."
        )
    if major == own_major and minor > own_minor:
        return [
            f"The package uses the newer format version {version}. "
            "Details this server does not know are left out."
        ]
    return []


def _first_error(exc: ValidationError) -> str:
    error = exc.errors()[0]
    place = ".".join(str(part) for part in error["loc"])
    return f"{place}: {error['msg']}" if place else str(error["msg"])


def _check_suffix(filename: str, kind: PackageKind) -> None:
    suffix = os.path.splitext(filename)[1].lower()
    if suffix in SUFFIXES.values() and suffix != SUFFIXES[kind]:
        raise PackageError(
            f"The file ends in {suffix}, but its content belongs in a {SUFFIXES[kind]} file."
        )


def _check_structure(manifest: PackageManifest) -> None:
    if not manifest.package.title.strip():
        raise PackageError("The package has no title.")
    if manifest.kind == "deck":
        if manifest.deck is None:
            raise PackageError("The package contains no deck.")
        return
    if manifest.deck is not None:
        raise PackageError("A card package cannot contain a deck.")
    if not manifest.cards:
        raise PackageError("The package contains no cards.")


def _validated[T: BaseModel](model: type[T], entry: PackageCard, label: str) -> T:
    try:
        return model.model_validate(entry.definition)
    except ValidationError as exc:
        raise PackageError(f"{label}: {_first_error(exc)}") from exc


def _definition(entry: PackageCard) -> CardDefinition:
    card_id = _validated(PackageCardIdentity, entry, "A card").id
    label = f"Card {card_id}"
    content = _validated(CardContent, entry, label)
    if content.set_id.strip().upper() == "CORE":
        # Foreign cards never pose as the server's base set.
        content.set_id = "OWN"
    try:
        return card_from_content(content, card_id, origin="imported")
    except CardContentError as exc:
        raise PackageError(f"{label}: {exc}") from exc


def _card(archive: _Archive, entry: PackageCard) -> LoadedCard:
    card = _definition(entry)
    image = _image(archive, entry.image, f"Card {card.id}") if entry.image else None
    return LoadedCard(str(entry.origin_id), card, image)


def _image(archive: _Archive, name: str, label: str) -> PackageImage:
    return checked_image(archive.read(name, MAX_IMAGE_BYTES), label)


def _check_unique(cards: list[LoadedCard]) -> None:
    for values in ([item.card.id for item in cards], [item.origin_id for item in cards]):
        if len(set(values)) != len(values):
            raise PackageError("The package contains the same card twice.")


def _check_deck(deck: PackageDeck, packed: set[str]) -> None:
    entries = [(entry.card_id, entry.base) for entry in deck.cards]
    if len(set(entries)) != len(entries):
        raise PackageError("The deck lists the same card twice.")
    for card_id, base in entries:
        if base and card_id not in BASE_SET_CARDS:
            raise PackageError(
                f"The deck needs the base card {card_id}, which this server does not know."
            )
        if not base and card_id not in packed:
            raise PackageError(f"The deck uses the card {card_id}, which is not in the package.")
    if deck.cover_source == "card" and (deck.cover_card_id, False) not in entries:
        raise PackageError("The deck's cover card is not in the package.")
