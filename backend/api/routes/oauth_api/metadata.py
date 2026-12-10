"""OAuth authorization server metadata, JWKS, registration, and userinfo."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.oauth_api.common import (
    MCP_SCOPES_SUPPORTED,
    SCOPES_SUPPORTED,
    auth_settings,
    base_url,
    canonical_resource,
)
from backend.core.database import get_db
from backend.core.mcp_oauth import external_oauth_config, validate_internal_oauth_token
from backend.core.oauth_common import random_token, sha256_hex
from backend.core.oauth_keys import SIGNING_ALGORITHM, get_public_jwks
from backend.models.oauth_client import OAuthClient

router = APIRouter()


async def _require_internal_oauth_enabled(db: AsyncSession) -> dict[str, Any]:
    settings_data = await auth_settings(db)
    if not (settings_data.get("mcp_oauth") or {}).get("internal_enabled"):
        raise HTTPException(status_code=404, detail="Internal OAuth is not enabled")
    return settings_data


async def _require_mcp_oauth_config(db: AsyncSession) -> tuple[bool, str]:
    """Return ``(internal_enabled, external_issuer)``, or raise 404 when neither applies.

    The protected-resource metadata is not tied to the built-in authorization
    server: an external-only setup (Keycloak and friends) still needs it so that
    auto-discovering MCP clients can find the right authorization server. The
    external setup only counts once issuer and audience are configured, matching
    what ``/mcp`` will actually accept.
    """
    settings_data = await auth_settings(db)
    mcp_oauth = settings_data.get("mcp_oauth") or {}
    external = external_oauth_config(settings_data)
    internal = bool(mcp_oauth.get("internal_enabled"))
    external_issuer = external[0] if external else ""
    if not internal and not external_issuer:
        raise HTTPException(status_code=404, detail="MCP OAuth is not enabled")
    return internal, external_issuer


@router.get("/.well-known/oauth-protected-resource")
async def oauth_protected_resource(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    internal, external_issuer = await _require_mcp_oauth_config(db)
    authorization_servers: list[str] = []
    scopes: list[str] = list(MCP_SCOPES_SUPPORTED)
    if internal:
        authorization_servers.append(base_url(request))
        scopes = list(SCOPES_SUPPORTED)
    if external_issuer and external_issuer not in authorization_servers:
        authorization_servers.append(external_issuer)
    return {
        "resource": canonical_resource(request),
        "authorization_servers": authorization_servers,
        "scopes_supported": scopes,
        "bearer_methods_supported": ["header"],
    }


@router.get("/.well-known/oauth-authorization-server")
async def oauth_authorization_server(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    settings_data = await _require_internal_oauth_enabled(db)
    dynamic_registration = (settings_data.get("mcp_oauth") or {}).get(
        "allow_dynamic_client_registration"
    )
    url = base_url(request)
    metadata: dict[str, Any] = {
        "issuer": url,
        "authorization_endpoint": f"{url}/oauth/authorize",
        "token_endpoint": f"{url}/oauth/token",
        "jwks_uri": f"{url}/oauth/jwks",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "client_secret_basic",
            "client_secret_post",
            "none",
        ],
        "id_token_signing_alg_values_supported": [SIGNING_ALGORITHM],
        "authorization_response_iss_parameter_supported": True,
        "client_id_metadata_document_supported": True,
        "scopes_supported": SCOPES_SUPPORTED,
    }
    if dynamic_registration:
        metadata["registration_endpoint"] = f"{url}/oauth/register"
    return metadata


@router.get("/.well-known/openid-configuration")
async def openid_configuration(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    metadata = await oauth_authorization_server(request, db)
    metadata.update(
        {
            "userinfo_endpoint": f"{base_url(request)}/oauth/userinfo",
            "subject_types_supported": ["public"],
            "claims_supported": ["sub", "preferred_username", "name", "email"],
        }
    )
    return metadata


@router.get("/oauth/jwks")
async def oauth_jwks(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _require_internal_oauth_enabled(db)
    return await get_public_jwks(db)


@router.post("/oauth/register")
async def oauth_register(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    settings_data = await _require_internal_oauth_enabled(db)
    if not (settings_data.get("mcp_oauth") or {}).get("allow_dynamic_client_registration"):
        raise HTTPException(status_code=403, detail="Dynamic client registration is disabled")
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="invalid_client_metadata")
    application_type = str(body.get("application_type") or "web")
    if application_type not in {"web", "native"}:
        raise HTTPException(status_code=400, detail="invalid_application_type")
    redirect_uris = body.get("redirect_uris") or []
    if not isinstance(redirect_uris, list) or not redirect_uris:
        raise HTTPException(status_code=400, detail="redirect_uris required")
    from backend.api.routes.oauth_api.common import _valid_redirect_uri

    if not all(isinstance(u, str) and _valid_redirect_uri(u) for u in redirect_uris):
        raise HTTPException(status_code=400, detail="invalid_redirect_uri")
    token_auth = str(body.get("token_endpoint_auth_method") or "none")
    confidential = token_auth in {"client_secret_basic", "client_secret_post"}
    client_secret = random_token(32) if confidential else None
    requested_scope = str(body.get("scope") or "openid profile email mcp:read")
    scope_set = set(requested_scope.split())
    if not scope_set.issubset(set(SCOPES_SUPPORTED)):
        raise HTTPException(status_code=400, detail="invalid_scope")
    client = OAuthClient(
        client_id=random_token(18),
        client_secret_hash=sha256_hex(client_secret) if client_secret else None,
        client_name=str(body.get("client_name") or "MCP Client")[:200],
        redirect_uris=[str(uri) for uri in redirect_uris],
        grant_types=body.get("grant_types") or ["authorization_code", "refresh_token"],
        response_types=body.get("response_types") or ["code"],
        scope=" ".join([s for s in SCOPES_SUPPORTED if s in scope_set]),
        token_endpoint_auth_method=token_auth,
        is_confidential=confidential,
        is_dynamic=True,
    )
    db.add(client)
    await db.commit()
    response: dict[str, Any] = {
        "client_id": client.client_id,
        "client_name": client.client_name,
        "application_type": application_type,
        "redirect_uris": client.redirect_uris,
        "grant_types": client.grant_types,
        "response_types": client.response_types,
        "token_endpoint_auth_method": client.token_endpoint_auth_method,
    }
    if client_secret:
        response["client_secret"] = client_secret
    return response


@router.get("/oauth/userinfo")
async def oauth_userinfo(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    await _require_internal_oauth_enabled(db)
    auth = request.headers.get("authorization")
    if not auth or not auth.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": f'Bearer resource="{canonical_resource(request)}"'},
        )
    principal = await validate_internal_oauth_token(
        db,
        auth.split(" ", 1)[1].strip(),
        expected_resource=canonical_resource(request),
        expected_issuer=base_url(request),
    )
    if principal is None:
        raise HTTPException(status_code=401, detail="Invalid bearer token")
    return {
        "sub": principal.user.id,
        "preferred_username": principal.user.username,
        "name": getattr(principal.user, "display_name", principal.user.username),
    }
