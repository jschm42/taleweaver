"""OAuth/OIDC API routes for app login and MCP authorization."""

import httpx  # Re-exported so tests can patch the shared HTTP client.
from fastapi import APIRouter

from . import flows, login, metadata

# Root-mounted endpoints: RFC discovery/well-known and OAuth protocol endpoints.
router = APIRouter(tags=["OAuth"])
router.include_router(metadata.router)
router.include_router(flows.router)

# App-facing OIDC login endpoints, also mounted under /api by main.
app_router = APIRouter(tags=["OAuth"])
app_router.include_router(login.router)

__all__ = ["httpx", "router", "app_router"]
