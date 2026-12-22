"""Image origins of the adventure library sources (see ``library_core/image_csp.py``)."""

from __future__ import annotations

from backend.services.adventure_library.sources import LibrarySettings, available_sources
from backend.services.library_core.image_csp import source_origins, with_image_origins

__all__ = ["image_origins", "with_image_origins"]


def image_origins(config: LibrarySettings) -> list[str]:
    """Origins of every adventure source players can browse."""
    return source_origins(available_sources(config))
