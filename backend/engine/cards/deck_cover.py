"""Deck covers: which image a deck shows, the cover prompt, and the check of uploaded images.

A deck shows its own image, the artwork of a chosen card, or (no choice made) the artwork of
the first illustrated card. A chosen card that left the deck or has no artwork falls back to
the automatic cover.
"""

from __future__ import annotations

import io
import os
import uuid
from typing import Any, Literal, Optional

from PIL import Image, ImageOps

from backend.engine.cards.art import ART_FORMAT_RULES, MAX_PROMPT_CHARS
from backend.engine.cards.models import CardDefinition, DeckEntry
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url

MAX_COVER_BYTES = 8 * 1024 * 1024
MAX_COVER_PIXELS = 50_000_000
COVER_SIZE = (1024, 1536)
_UPLOAD_FORMATS = ("PNG", "JPEG", "WEBP")

CoverSource = Literal["auto", "card", "image"]


class CoverError(ValueError):
    """The uploaded file cannot be used as a cover; the message is shown to the player."""


def deck_cover(
    entries: list[DeckEntry],
    catalog: dict[str, CardDefinition],
    *,
    card_id: Optional[str] = None,
    image_url: Optional[str] = None,
) -> dict[str, Any]:
    """The stored choice and the image the deck shows (``image_url``, None without any art)."""
    if image_url:
        return {"source": "image", "card_id": None, "image_url": image_url}
    art = {
        entry.card_id: catalog[entry.card_id].image_url
        for entry in entries
        if entry.card_id in catalog and catalog[entry.card_id].image_url
    }
    if card_id and card_id in art:
        return {"source": "card", "card_id": card_id, "image_url": art[card_id]}
    return {"source": "auto", "card_id": None, "image_url": next(iter(art.values()), None)}


def deck_cover_description(name: str, description: str, card_names: list[str]) -> str:
    """What the cover is about, from the deck's texts."""
    parts = [f"Cover of the fantasy card deck '{name}'"]
    if description:
        parts.append(description)
    if card_names:
        parts.append(f"Cards in the deck: {', '.join(card_names)}")
    return ". ".join(parts)


def deck_cover_prompt(subject: str) -> str:
    """An illustration-only 2:3 image prompt for ``subject``."""
    room = MAX_PROMPT_CHARS - len(ART_FORMAT_RULES) - 2
    return f"{subject.strip()[:room].rstrip('.')}. {ART_FORMAT_RULES}"


def store_cover_upload(folder: str, data: bytes, size: tuple[int, int] = COVER_SIZE) -> str:
    """Crops an uploaded image to ``size``'s aspect around its center, writes it into ``folder``."""
    if not data or len(data) > MAX_COVER_BYTES:
        raise CoverError("The file must be an image of at most 8 MB.")
    try:
        with Image.open(io.BytesIO(data), formats=_UPLOAD_FORMATS) as source:
            if source.width * source.height > MAX_COVER_PIXELS:
                raise CoverError("The image is too large. Use at most 50 megapixels.")
            cover = _fit_cover(source, size)
    except CoverError:
        raise
    except Exception as exc:
        raise CoverError("The file is not a readable PNG, JPEG or WEBP image.") from exc
    path = assert_within_data_dir(os.path.join(folder, f"{uuid.uuid4().hex}.webp"))
    cover.save(path, format="WEBP", quality=90)
    return local_path_to_data_url(path)


def _fit_cover(source: Image.Image, target: tuple[int, int]) -> Image.Image:
    upright = ImageOps.exif_transpose(source).convert("RGB")
    # Small images keep their resolution: only the crop is needed, not an upscale.
    scale = min(1.0, upright.width / target[0], upright.height / target[1])
    size = (max(2, round(target[0] * scale)), max(2, round(target[1] * scale)))
    return ImageOps.fit(upright, size, method=Image.Resampling.LANCZOS)
