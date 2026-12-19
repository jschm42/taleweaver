"""Serves the SPA's ``index.html`` with the library source origins in its image CSP.

See ``backend/services/library_core/image_csp.py``. ``no-cache`` makes browsers ask
again on every visit, so a source the admin adds is allowed from the next page load on.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.services.library_core.image_csp import with_image_origins
from backend.services.library_origins import library_image_origins


async def index_response(db: AsyncSession, index_path: Path) -> HTMLResponse:
    html = await asyncio.to_thread(index_path.read_text, encoding="utf-8")
    origins = await library_image_origins(db)
    return HTMLResponse(with_image_origins(html, origins), headers={"Cache-Control": "no-cache"})
