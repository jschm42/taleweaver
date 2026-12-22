"""Default characters shipped with TaleWeaver in ``default_characters/`` for players to copy.

Each ``<key>.json`` holds one character sheet; its portrait WebP lies next to it.
Copying creates an own ``UserCharacter`` row and portrait file so the player may edit or
delete it freely.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
import uuid
from pathlib import Path
from typing import Annotated, Any, Optional

import uuid6
from PIL import Image
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.characters.library import library_sheet, portrait_dir, remove_portrait
from backend.models.user_character import UserCharacter
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url

logger = logging.getLogger(__name__)

DEFAULTS_DIR = Path(__file__).parent / "default_characters"
_PREVIEW_SIZE = (384, 576)


class DefaultCharacter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]*$")]
    image: Optional[
        Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]*\.(webp|png|jpg)$")]
    ] = None
    sheet: dict[str, Any]

    def image_path(self) -> Optional[Path]:
        return DEFAULTS_DIR / self.image if self.image else None


def load_default_characters() -> dict[str, DefaultCharacter]:
    """All default characters by key; broken entries are logged and skipped."""
    found: dict[str, DefaultCharacter] = {}
    if not DEFAULTS_DIR.is_dir():
        return found
    for path in sorted(DEFAULTS_DIR.glob("*.json")):
        try:
            entry = DefaultCharacter.model_validate_json(path.read_bytes())
        except (OSError, ValidationError) as error:
            logger.warning("Default character %s skipped: %s", path.name, error)
            continue
        image = entry.image_path()
        if image and not image.is_file():
            logger.warning("Default character %s skipped: missing %s", path.name, entry.image)
            continue
        found[entry.key] = entry
    return found


def _preview(path: Path) -> str:
    """Small data URL preview; players get their own file on copy."""
    with Image.open(path) as source:
        small = source.convert("RGB")
    small.thumbnail(_PREVIEW_SIZE)
    buffer = io.BytesIO()
    small.save(buffer, format="WEBP", quality=75)
    return f"data:image/webp;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"


def default_character_cards() -> list[dict[str, Any]]:
    """Default characters formatted for the client library view."""
    cards: list[dict[str, Any]] = []
    for key, entry in load_default_characters().items():
        image = entry.image_path()
        cards.append(
            {
                "key": key,
                "name": str(entry.sheet.get("name") or key),
                "role": str(entry.sheet.get("role") or ""),
                "teaser": str(entry.sheet.get("teaser") or ""),
                "image_url": _preview(image) if image else None,
            }
        )
    return cards


def _copy_portrait(source: Path, user_id: str) -> str:
    name = f"{uuid.uuid4().hex}{source.suffix}"
    target = assert_within_data_dir(os.path.join(portrait_dir(user_id), name))
    with open(target, "wb") as handle:
        handle.write(source.read_bytes())
    return local_path_to_data_url(target)


async def import_default_character(
    db: AsyncSession, default: DefaultCharacter, user_id: str
) -> UserCharacter:
    """Saves an own copy of ``default`` (with its portrait) into ``user_id``'s library."""
    character_id = str(uuid6.uuid7())
    portrait_url: Optional[str] = None
    try:
        image = default.image_path()
        if image:
            portrait_url = await asyncio.to_thread(_copy_portrait, image, user_id)
        sheet = library_sheet({**default.sheet, "profile_image": portrait_url}, character_id)
        if not sheet:
            raise ValueError(f"Default character '{default.key}' has no valid name.")
        character = UserCharacter(id=character_id, user_id=user_id, sheet=sheet)
        db.add(character)
        await db.commit()
        await db.refresh(character)
    except BaseException:
        await db.rollback()
        remove_portrait(user_id, portrait_url)
        raise
    return character
