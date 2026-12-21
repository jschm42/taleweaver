"""The player's pictures of core cards, which a deck package carries next to its own cards.

Core cards themselves are never packed: every server has them, but without artwork. A deck takes
along the pictures its owner gave them. The importing player keeps their own pictures; only core
cards without one take the picture from the file. Such a picture remembers the deck it came with
(``art_source``), so it is never passed on as part of another deck.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.cards.packages.content import (
    LoadedPackage,
    PackageImage,
    file_digest,
    stored_image,
)
from backend.engine.cards.packages.releases import is_older
from backend.models.user_card import UserCard

ART_SOURCE_KEY = "art_source"


def art_source(package: LoadedPackage, image: PackageImage) -> dict[str, str]:
    """What the row of a core card remembers about a picture taken from ``package``."""
    return {
        "origin_id": str(package.info.origin_id),
        "release": package.info.release,
        "digest": image.digest,
    }


def _current_source(row: UserCard) -> Optional[dict[str, Any]]:
    """The deck the card's picture came with; None once the player chose another picture."""
    source = (row.definition or {}).get(ART_SOURCE_KEY)
    if not isinstance(source, dict) or source.get("digest") != file_digest(row.image_url):
        return None
    return source


def exported_pictures(
    card_ids: list[str], rows: dict[str, UserCard], *, installed_as: Optional[str]
) -> dict[str, PackageImage]:
    """Pictures of core cards by card id.

    ``installed_as`` is the ``origin_id`` of an unchanged installed deck. It passes on only the
    pictures it came with, an own deck only those the player added.
    """
    pictures: dict[str, PackageImage] = {}
    for card_id in card_ids:
        row = rows.get(card_id)
        if row is None or not row.image_url:
            continue
        source = _current_source(row)
        if (source.get("origin_id") if source else None) != installed_as:
            continue
        image = stored_image(row.image_url, f"Card {card_id}")
        if image:
            pictures[card_id] = image
    return pictures


def takes_picture(package: LoadedPackage, card_id: str, row: Optional[UserCard]) -> bool:
    """Whether importing ``package`` gives the core card its picture from the file."""
    image = package.core_pictures.get(card_id)
    if image is None:
        return False
    current = file_digest(row.image_url) if row else None
    if row is None or current is None:
        return True
    source = _current_source(row)
    if source is None or source.get("origin_id") != str(package.info.origin_id):
        return False
    return image.digest != current and not is_older(
        package.info.release, str(source.get("release") or "")
    )
