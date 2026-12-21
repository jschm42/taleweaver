"""Checked package content in memory, and the hashes that detect changes."""

from __future__ import annotations

import hashlib
import io
import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Optional

from PIL import Image

from backend.engine.cards.models import CardDefinition, RulesVariant
from backend.engine.cards.packages.schema import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS,
    PackageDeck,
    PackageError,
    PackageInfo,
    PackageKind,
    PackageManifest,
)
from backend.utils.image_files import local_image_file
from backend.utils.path_security import data_url_to_local_path

_EXT_BY_FORMAT = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
# Not part of what the author made: names on this server, and text the engine renders.
_HASH_EXCLUDE = {"id", "set_id", "origin", "image_url", "rules_text"}

# Decks once carried dice. The default ones stay in the hash, so decks installed back then do not
# look edited.
_FORMER_DICE = [["Standard d6", 6, [1, 2, 3, 4, 5, 6]]] * 3


@dataclass(frozen=True)
class PackageImage:
    data: bytes
    ext: str

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass(frozen=True)
class LoadedCard:
    """A validated card; ``card.id`` is its id inside the package."""

    origin_id: str
    card: CardDefinition
    image: Optional[PackageImage] = None

    @property
    def content_hash(self) -> str:
        return card_hash(self.card, self.image.digest if self.image else None)


@dataclass
class LoadedPackage:
    kind: PackageKind
    info: PackageInfo
    cards: list[LoadedCard]
    deck: Optional[PackageDeck] = None
    cover: Optional[PackageImage] = None
    warnings: list[str] = field(default_factory=list)
    # The author's pictures of core cards in the deck, by card id.
    core_pictures: dict[str, PackageImage] = field(default_factory=dict)

    def set_origin(self, origin: str) -> None:
        """Marks the cards as ``imported`` (a file) or ``library`` (a card source)."""
        for item in self.cards:
            item.card.origin = origin


@dataclass
class PackageOutline:
    """The manifest of a package without its images."""

    manifest: PackageManifest
    # In the order of ``manifest.cards``.
    cards: list[LoadedCard]
    # Where the author's pictures of core cards are shown from, by card id.
    core_picture_urls: dict[str, str] = field(default_factory=dict)


def checked_image(data: bytes, label: str) -> PackageImage:
    """Accepts only real PNG, JPEG or WEBP files of a sane size."""
    if len(data) > MAX_IMAGE_BYTES:
        raise PackageError(f"{label}: the image is larger than 10 MB.")
    try:
        with Image.open(io.BytesIO(data), formats=tuple(_EXT_BY_FORMAT)) as image:
            pixels = image.width * image.height
            ext = _EXT_BY_FORMAT[str(image.format)]
            image.verify()
    except Exception as exc:
        raise PackageError(f"{label}: not a readable PNG, JPEG or WEBP image.") from exc
    if pixels > MAX_IMAGE_PIXELS:
        raise PackageError(f"{label}: the image has more than 50 megapixels.")
    return PackageImage(data, ext)


def stored_image(url: Optional[str], label: str) -> Optional[PackageImage]:
    """The image behind a collection URL; None when there is none."""
    path = local_image_file(url)
    if not path:
        return None
    if os.path.getsize(path) > MAX_IMAGE_BYTES:
        raise PackageError(f"{label}: the image is larger than 10 MB.")
    with open(path, "rb") as handle:
        return checked_image(handle.read(), label)


def file_digest(url: Optional[str]) -> Optional[str]:
    """The digest of a stored image, comparable with ``PackageImage.digest``."""
    path = data_url_to_local_path(url or "")
    if not path or not os.path.isfile(path):
        return None
    stat = os.stat(path)
    return _digest_of(str(url), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=4096)
def _digest_of(url: str, _modified: int, _size: int) -> Optional[str]:
    """Collections are listed often; a file is only read again when it changed."""
    path = local_image_file(url)
    if not path:
        return None
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _hash(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def card_hash(card: CardDefinition, image_digest: Optional[str]) -> str:
    content = card.model_dump(mode="json", exclude=_HASH_EXCLUDE)
    # Younger than the first stored hashes: unset they must not change them.
    for key in ("dice_price", "based_on"):
        if content.get(key) is None:
            content.pop(key, None)
    for ability in content["abilities"]:
        for key in ("dice_cost", "per_discard"):
            if ability.get(key) is None:
                ability.pop(key, None)
    return _hash([content, image_digest])


def release_hash(package: LoadedPackage, deck_content: str) -> str:
    """Everything a deck release contains: its own content, its cards and what it says."""
    info = package.info.model_dump(mode="json", exclude={"origin_id", "release", "cover"})
    content = [deck_content, sorted(item.content_hash for item in package.cards), info]
    if package.core_pictures:
        # Younger than the first stored hashes: without pictures they stay the same.
        content.append({key: image.digest for key, image in package.core_pictures.items()})
    return _hash(content)


def deck_hash(
    *,
    name: str,
    description: str,
    variant: RulesVariant,
    image_style: Optional[str],
    counts: dict[str, int],
    cover: tuple[str, Optional[str]],
) -> str:
    """``counts`` uses collection card ids; ``cover`` is the source plus card id or digest."""
    return _hash(
        [
            name,
            description,
            variant.value,
            image_style or None,
            sorted(counts.items()),
            _FORMER_DICE,
            list(cover),
        ]
    )
