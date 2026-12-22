"""Origins of every library source (adventures and cards) for the portal's image CSP."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.services.adventure_library.index_csp import image_origins
from backend.services.adventure_library.source_access import library_settings
from backend.services.card_library.source_access import card_image_origins


async def library_image_origins(db: AsyncSession) -> list[str]:
    adventures = image_origins(await library_settings(db))
    return list(dict.fromkeys([*adventures, *await card_image_origins(db)]))
