"""Writes package content as a ``.cardz`` / ``.deckz`` archive."""

from __future__ import annotations

import io
import zipfile
from uuid import UUID

from backend.engine.cards.packages.content import LoadedPackage, PackageImage
from backend.engine.cards.packages.schema import (
    MANIFEST_NAME,
    MAX_PACKAGE_BYTES,
    PackageCard,
    PackageError,
    PackageManifest,
)

# Both only mean something in the collection the card comes from.
_DEFINITION_EXCLUDE = {"origin", "image_url"}


class _Assets:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def add(self, stem: str, image: PackageImage) -> str:
        name = f"assets/{stem}.{image.ext}"
        number = 2
        while name in self.files:
            name = f"assets/{stem}_{number}.{image.ext}"
            number += 1
        self.files[name] = image.data
        return name


def write_package(package: LoadedPackage) -> bytes:
    assets = _Assets()
    cover = assets.add("cover", package.cover) if package.cover else None
    deck = package.deck
    if deck:
        pictures = {
            card_id: assets.add(card_id.lower(), image)
            for card_id, image in package.core_pictures.items()
        }
        entries = [
            entry.model_copy(update={"image": pictures.get(entry.card_id) if entry.base else None})
            for entry in deck.cards
        ]
        deck = deck.model_copy(update={"cards": entries})
    manifest = PackageManifest(
        kind=package.kind,
        package=package.info.model_copy(update={"cover": cover}),
        cards=[
            PackageCard(
                origin_id=UUID(item.origin_id),
                image=assets.add(item.card.id.lower(), item.image) if item.image else None,
                definition=item.card.model_dump(
                    mode="json", exclude=_DEFINITION_EXCLUDE, exclude_none=True
                ),
            )
            for item in package.cards
        ],
        deck=deck,
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_NAME, manifest.model_dump_json(indent=2, exclude_none=True))
        for name, data in assets.files.items():
            # Images are compressed already.
            archive.writestr(name, data, compress_type=zipfile.ZIP_STORED)
    content = buffer.getvalue()
    if len(content) > MAX_PACKAGE_BYTES:
        raise PackageError("The package would be larger than 50 MB. Export fewer cards.")
    return content
