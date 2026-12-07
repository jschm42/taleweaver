"""Public URL helpers shared by the MCP endpoint and the OAuth/OIDC endpoints.

Behind a TLS-terminating reverse proxy ``request.base_url`` is usually the
internal address (``http://backend:8000``) while clients and identity providers
see the configured public origin. Everything that ends up in a token claim, a
discovery document, a redirect or an ``Origin`` check must therefore use the
same public base URL.
"""

from __future__ import annotations

from fastapi import Request

from backend.core.config import settings


def public_base_url(request: Request) -> str:
    """Return the externally visible base URL for this request."""
    configured = str(getattr(settings, "PUBLIC_BASE_URL", "") or "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def canonical_mcp_resource(request: Request) -> str:
    """Return the canonical RFC 8707 resource identifier of the MCP endpoint."""
    return f"{public_base_url(request)}/mcp"


def protected_resource_metadata_url(request: Request) -> str:
    """Return the OAuth protected resource metadata URL advertised to clients."""
    return f"{public_base_url(request)}/.well-known/oauth-protected-resource"


def allowed_browser_origins(request: Request) -> set[str]:
    """Origins that may call the MCP endpoint from a browser.

    The public base URL covers proxied deployments; the localhost entries keep
    the Vite dev server and local builds working.
    """
    origins = {public_base_url(request)}
    for host in ("localhost", "127.0.0.1"):
        origins.add(f"http://{host}:{settings.FRONTEND_PORT}")
    return origins
