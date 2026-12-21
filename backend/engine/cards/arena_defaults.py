"""Default arenas: shipped with TaleWeaver in ``default_arenas/``, for players to import.

Each ``<key>.json`` is one arena; its background lies next to it. A new file is a new default
arena, nothing else needs to change::

    {"name": "Boneyard", "style": "eldritch", "image": "boneyard.webp", "image_prompt": "...",
     "music": {"tracks": [{"title": "Dirge", "url": "https://..."}]}}

Only ``name`` is required; ``music`` is described in ``arena_default_music.py``. An import copies
everything, so the player may change or delete the arena like any other.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
import uuid
from pathlib import Path
from typing import Annotated, Optional

from PIL import Image
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.ui_theme import UI_SKINS
from backend.engine.cards.arena_default_music import DefaultMusic, MusicImport
from backend.engine.cards.arenas import MAX_ARENA_NAME_CHARS
from backend.engine.cards.art import MAX_PROMPT_CHARS, deck_art_dir, remove_card_art
from backend.models.user_card_arena import UserCardArena
from backend.utils.path_security import assert_within_data_dir, local_path_to_data_url

logger = logging.getLogger(__name__)

DEFAULTS_DIR = Path(__file__).parent / "default_arenas"
_PREVIEW_SIZE = (640, 360)


class DefaultArena(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ARENA_NAME_CHARS),
    ]
    style: str = "classic"
    # A file name in the same folder, never a path.
    image: Optional[
        Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]*\.(webp|png|jpg)$")]
    ] = None
    image_prompt: str = Field(default="", max_length=MAX_PROMPT_CHARS)
    music: Optional[DefaultMusic] = None

    @field_validator("style")
    @classmethod
    def _known_style(cls, value: str) -> str:
        if value not in UI_SKINS:
            raise ValueError("unknown arena design")
        return value

    def image_path(self) -> Optional[Path]:
        return DEFAULTS_DIR / self.image if self.image else None

    def missing_files(self) -> list[str]:
        names = [self.image] if self.image else []
        names += self.music.files() if self.music else []
        return [name for name in names if not (DEFAULTS_DIR / name).is_file()]


def load_default_arenas() -> dict[str, DefaultArena]:
    """All default arenas by key (the file name); broken files are left out and logged."""
    found: dict[str, DefaultArena] = {}
    for path in sorted(DEFAULTS_DIR.glob("*.json")):
        try:
            arena = DefaultArena.model_validate_json(path.read_bytes())
        except (OSError, ValidationError) as error:
            logger.warning("Default arena %s skipped: %s", path.name, error)
            continue
        missing = arena.missing_files()
        if missing:
            logger.warning("Default arena %s skipped: missing %s", path.name, ", ".join(missing))
            continue
        found[path.stem] = arena
    return found


def _preview(path: Path) -> str:
    """A small data URL: the files are not served, players only get their own copy."""
    with Image.open(path) as source:
        small = source.convert("RGB")
    small.thumbnail(_PREVIEW_SIZE)
    buffer = io.BytesIO()
    small.save(buffer, format="WEBP", quality=75)
    return f"data:image/webp;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"


def default_arena_cards() -> list[dict[str, Optional[str]]]:
    """The default arenas for the client."""
    cards: list[dict[str, Optional[str]]] = []
    for key, arena in load_default_arenas().items():
        image = arena.image_path()
        cards.append(
            {
                "key": key,
                "name": arena.name,
                "style": arena.style,
                "image_url": _preview(image) if image else None,
                "music": arena.music.label if arena.music else None,
            }
        )
    return cards


def _copy_image(source: Path, user_id: str) -> str:
    name = f"{uuid.uuid4().hex}{source.suffix}"
    target = assert_within_data_dir(os.path.join(deck_art_dir(user_id), name))
    with open(target, "wb") as handle:
        handle.write(source.read_bytes())
    return local_path_to_data_url(target)


async def import_default_arena(
    db: AsyncSession, default: DefaultArena, user_id: str
) -> UserCardArena:
    """Saves an own copy of the arena with its image and music.

    Raises ``MusicInputError`` when "My music" has no room; nothing is kept then.
    """
    arena = UserCardArena(
        user_id=user_id,
        name=default.name,
        style=default.style,
        image_prompt=default.image_prompt or None,
    )
    music = MusicImport(db, user_id, DEFAULTS_DIR)
    try:
        if default.music:
            await music.apply(arena, default.music)
        image = default.image_path()
        if image:
            arena.image_url = await asyncio.to_thread(_copy_image, image, user_id)
        db.add(arena)
        await db.commit()
    except BaseException:
        await db.rollback()
        music.undo_files()
        remove_card_art(user_id, arena.image_url)
        raise
    return arena
