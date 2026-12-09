"""Adds the origins of the adventure library sources to the portal's image CSP.

``frontend/index.html`` carries a Content-Security-Policy meta tag whose ``img-src`` lists
the hosts the browser may load images from. Library covers are linked straight from their
source, so every configured source (built-in and admin sources) must be allowed there. The
backend serves ``index.html`` through :func:`with_image_origins`; the Vite dev server asks
``GET /api/adventures/library/image-origins`` and does the same (``frontend/vite.config.ts``).

Only built-in and admin sources exist, so the list is the same for every visitor and can be
filled in before anyone is signed in.
"""

from __future__ import annotations

import re

from backend.services.adventure_library.sources import (
    LibrarySettings,
    available_sources,
    image_origin,
)

# The img-src directive inside the CSP meta tag's content attribute.
_IMG_SRC = re.compile(r"(http-equiv=\"Content-Security-Policy\"[^>]*?img-src)([^;\"]*)", re.S)


def image_origins(config: LibrarySettings) -> list[str]:
    """Origins of every source players can browse, without duplicates, in source order."""
    origins: list[str] = []
    for source in available_sources(config):
        origin = image_origin(source.url)
        if origin and origin not in origins:
            origins.append(origin)
    return origins


def with_image_origins(html: str, origins: list[str]) -> str:
    """``html`` with ``origins`` added to the ``img-src`` of its CSP meta tag.

    Origins already listed are not repeated; without a CSP meta tag ``html`` is returned
    unchanged.
    """

    def extend(match: re.Match[str]) -> str:
        listed = match.group(2).split()
        extra = [origin for origin in origins if origin not in listed]
        return match.group(1) + match.group(2).rstrip() + "".join(f" {o}" for o in extra)

    return _IMG_SRC.sub(extend, html, count=1)
