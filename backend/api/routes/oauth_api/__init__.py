"""OAuth/OIDC API routes for app login and MCP authorization."""

import httpx  # Re-exported so tests can patch the shared HTTP client.
from fastapi import APIRouter

from . import flows, login, metadata

router = APIRouter(tags=["OAuth"])
router.include_router(metadata.router)
router.include_router(flows.router)
router.include_router(login.router)

__all__ = ["httpx", "router"]
