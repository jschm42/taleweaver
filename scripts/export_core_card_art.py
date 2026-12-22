"""Export a user's generated Core card & starter deck artwork into default_art/.

Resizes images to compact 2:3 WebP so the shipped assets stay crisp and lightweight.
Run from the repository root:

    poetry run python scripts/export_core_card_art.py --user admin
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.core.database import AsyncSessionLocal  # noqa: E402
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS  # noqa: E402
from backend.engine.cards.default_art import (  # noqa: E402
    DEFAULT_ART_DIR,
    DEFAULT_DECK_ART_DIR,
    starter_art_key,
)
from backend.models.user import User  # noqa: E402
from backend.models.user_card import UserCard  # noqa: E402
from backend.models.user_card_deck import UserCardDeck  # noqa: E402
from backend.utils.image_files import local_image_file  # noqa: E402

CARD_SIZE = (512, 768)
DECK_SIZE = (640, 960)
WEBP_QUALITY = 80


def _save_webp(src: str, dest: Path, max_size: tuple[int, int]) -> int:
    with Image.open(src) as raw:
        img = ImageOps.exif_transpose(raw).convert("RGB")
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, format="WEBP", quality=WEBP_QUALITY, method=4)
    return dest.stat().st_size


async def _export(username: str) -> None:
    starter_by_name = {deck.name: deck.id for deck in STARTER_DECKS.values()}
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == username))).scalars().first()
        if user is None:
            raise SystemExit(f"User '{username}' not found.")

        cards = (
            (await db.execute(select(UserCard).where(UserCard.user_id == user.id))).scalars().all()
        )
        card_count = 0
        total_bytes = 0
        for row in cards:
            if row.card_id not in BASE_SET_CARDS or not row.image_url:
                continue
            src = local_image_file(row.image_url)
            if not src:
                continue
            dest = DEFAULT_ART_DIR / f"{row.card_id}.webp"
            total_bytes += _save_webp(src, dest, CARD_SIZE)
            card_count += 1

        decks = (
            (await db.execute(select(UserCardDeck).where(UserCardDeck.user_id == user.id)))
            .scalars()
            .all()
        )
        exported_keys: set[str] = set()
        for deck in decks:
            starter_id = starter_by_name.get(deck.name)
            if not starter_id or not deck.cover_image_url:
                continue
            key = starter_art_key(starter_id)
            src = local_image_file(deck.cover_image_url)
            if not key or not src or key in exported_keys:
                continue
            dest = DEFAULT_DECK_ART_DIR / f"{key}.webp"
            total_bytes += _save_webp(src, dest, DECK_SIZE)
            exported_keys.add(key)

    mb = total_bytes / (1024 * 1024)
    print(
        f"Exported {card_count} card image(s) and {len(exported_keys)} deck cover(s) ({mb:.2f} MB)."
    )
    if exported_keys:
        print(f"Deck cover keys: {sorted(exported_keys)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="admin", help="Username whose generated art to export.")
    args = parser.parse_args()
    asyncio.run(_export(args.user))


if __name__ == "__main__":
    main()
