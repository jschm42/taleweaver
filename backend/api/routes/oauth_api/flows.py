"""OAuth authorization-code, refresh-token, and token issuance endpoints."""

from __future__ import annotations

import secrets
from typing import Any, Optional
from urllib.parse import urlparse

import uuid6
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.oauth_api.common import (
    SCOPES_SUPPORTED,
    base_url,
    canonical_resource,
    client_secret_ok,
    extract_client_auth,
    get_client,
    validate_resource,
)
from backend.core.auth import get_current_user
from backend.core.auth_settings import normalize_auth_settings
from backend.core.database import get_db
from backend.core.global_settings import read_server_settings
from backend.core.mcp_settings import normalize_utc
from backend.core.oauth_common import (
    OAUTH_ACCESS_TTL,
    OAUTH_CODE_TTL,
    OAUTH_REFRESH_TTL,
    build_url,
    random_token,
    sha256_hex,
    utc_now,
    verify_pkce_s256,
)
from backend.core.oauth_keys import get_active_signing_key, sign_oauth_jwt
from backend.models.oauth_client import OAuthClient
from backend.models.oauth_pending import OAuthPendingAuthorization
from backend.models.oauth_session import OAuthAuthorizationCode, OAuthToken
from backend.models.user import User


def secrets_compare(a: str, b: str) -> bool:
    return secrets.compare_digest(a, b)


router = APIRouter()

ACCESS_KIND = "access"
REFRESH_KIND = "refresh"


async def _require_internal_oauth_enabled(db: AsyncSession) -> dict[str, Any]:
    server = await read_server_settings(db)
    auth_cfg = normalize_auth_settings(server.auth_settings)
    mcp_oauth = auth_cfg.get("mcp_oauth") or {}
    if not mcp_oauth.get("internal_enabled"):
        raise HTTPException(status_code=404, detail="Internal OAuth is not enabled")
    return auth_cfg


def _normalize_scope(requested: str, client: OAuthClient) -> str:
    requested_set = set((requested or "").split())
    client_set = set((client.scope or "").split())
    allowed = set(SCOPES_SUPPORTED) & client_set
    if not requested_set:
        requested_set = allowed
    if not requested_set.issubset(allowed):
        raise HTTPException(status_code=400, detail="invalid_scope")
    # Preserve stable order
    return " ".join([s for s in SCOPES_SUPPORTED if s in requested_set])


async def _create_pending_authorization(
    *,
    request: Request,
    db: AsyncSession,
    user: User,
    client: OAuthClient,
    redirect_uri: str,
    state: Optional[str],
    scope: str,
    code_challenge: str,
    resource: Optional[str],
    nonce: Optional[str],
) -> dict[str, Any]:
    csrf = random_token(24)
    request_id = str(uuid6.uuid7())
    pending = OAuthPendingAuthorization(
        id=request_id,
        request_hash=sha256_hex(request_id),
        user_id=user.id,
        client_id=client.client_id,
        client_name=client.client_name,
        redirect_uri=redirect_uri,
        scope=scope,
        state=state,
        code_challenge=code_challenge,
        code_challenge_method="S256",
        resource=validate_resource(resource, canonical_resource(request)),
        nonce=nonce,
        csrf_token=csrf,
        expires_at=utc_now() + OAUTH_CODE_TTL,
    )
    db.add(pending)
    await db.commit()
    redirect_host = urlparse(redirect_uri).netloc or redirect_uri
    return {
        "request_id": request_id,
        "csrf_token": csrf,
        "client_id": client.client_id,
        "client_name": client.client_name,
        "redirect_host": redirect_host,
        "scopes": scope.split(),
        "state": state,
    }


async def _issue_authorization_code(
    *,
    request: Request,
    db: AsyncSession,
    user: User,
    response_type: str,
    client_id: str,
    redirect_uri: str,
    state: Optional[str],
    scope: str,
    code_challenge: Optional[str],
    code_challenge_method: str,
    resource: Optional[str],
    nonce: Optional[str],
) -> RedirectResponse:
    if response_type != "code":
        raise HTTPException(status_code=400, detail="unsupported_response_type")
    client = await get_client(db, client_id)
    if client is None or redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="invalid_client_or_redirect_uri")
    if not code_challenge or code_challenge_method != "S256":
        raise HTTPException(status_code=400, detail="pkce_s256_required")
    scope = _normalize_scope(scope, client)
    code = random_token(32)
    db.add(
        OAuthAuthorizationCode(
            code_hash=sha256_hex(code),
            client_id=client.client_id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            scope=scope,
            code_challenge=code_challenge,
            code_challenge_method="S256",
            nonce=nonce,
            resource=validate_resource(resource, canonical_resource(request)),
            expires_at=utc_now() + OAUTH_CODE_TTL,
        )
    )
    await db.commit()
    location = build_url(
        redirect_uri,
        {"code": code, "state": state, "iss": base_url(request)},
    )
    return RedirectResponse(location, status_code=302)


async def _get_authenticated_user(request: Request, db: AsyncSession) -> User | None:
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    try:
        return await get_current_user(auth_header.split(" ", 1)[1], db)
    except Exception:
        return None


@router.get("/oauth/authorize")
async def oauth_authorize(
    request: Request,
    response_type: str,
    client_id: str,
    redirect_uri: str,
    state: Optional[str] = None,
    scope: str = "",
    code_challenge: Optional[str] = None,
    code_challenge_method: str = "S256",
    resource: Optional[str] = None,
    nonce: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    await _require_internal_oauth_enabled(db)
    user = await _get_authenticated_user(request, db)
    if user is None:
        return RedirectResponse(
            build_url("/login", {"oauth_authorize": str(request.url)}), status_code=302
        )
    if response_type != "code":
        raise HTTPException(status_code=400, detail="unsupported_response_type")
    client = await get_client(db, client_id)
    if client is None or redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="invalid_client_or_redirect_uri")
    if not code_challenge or code_challenge_method != "S256":
        raise HTTPException(status_code=400, detail="pkce_s256_required")
    scope_norm = _normalize_scope(scope, client)
    pending = await _create_pending_authorization(
        request=request,
        db=db,
        user=user,
        client=client,
        redirect_uri=redirect_uri,
        state=state,
        scope=scope_norm,
        code_challenge=code_challenge,
        resource=resource,
        nonce=nonce,
    )
    return RedirectResponse(
        build_url("/oauth/consent", {"request_id": pending["request_id"]}), status_code=302
    )


@router.get("/oauth/authorize/pending/{request_id}")
async def oauth_authorize_pending(
    request_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_internal_oauth_enabled(db)
    row = (
        await db.execute(
            select(OAuthPendingAuthorization).where(
                OAuthPendingAuthorization.request_hash == sha256_hex(request_id)
            )
        )
    ).scalar_one_or_none()
    expires_at = normalize_utc(row.expires_at) if row else None
    if (
        row is None
        or row.user_id != current_user.id
        or row.consumed_at is not None
        or (expires_at and expires_at < utc_now())
    ):
        raise HTTPException(status_code=404, detail="Pending authorization not found")
    redirect_host = (
        row.redirect_uri.split("/")[2] if "://" in row.redirect_uri else row.redirect_uri
    )
    return {
        "request_id": request_id,
        "csrf_token": row.csrf_token,
        "client_id": row.client_id,
        "client_name": row.client_name,
        "redirect_host": redirect_host,
        "scopes": row.scope.split(),
        "redirect_uri": row.redirect_uri,
        "state": row.state,
    }


@router.post("/oauth/authorize/decision")
async def oauth_authorize_decision(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_internal_oauth_enabled(db)
    body = await request.json()
    request_id = str(body.get("request_id") or "")
    csrf_token = str(body.get("csrf_token") or "")
    approve = bool(body.get("approve"))
    if not request_id or not csrf_token:
        raise HTTPException(status_code=400, detail="invalid_request")
    row = (
        await db.execute(
            select(OAuthPendingAuthorization).where(
                OAuthPendingAuthorization.request_hash == sha256_hex(request_id)
            )
        )
    ).scalar_one_or_none()
    expires_at = normalize_utc(row.expires_at) if row else None
    if (
        row is None
        or row.user_id != current_user.id
        or row.consumed_at is not None
        or (expires_at and expires_at < utc_now())
    ):
        raise HTTPException(status_code=400, detail="invalid_request")
    if not secrets_compare(row.csrf_token, csrf_token):
        raise HTTPException(status_code=403, detail="invalid_csrf")
    row.consumed_at = utc_now()
    await db.commit()
    if not approve:
        location = build_url(
            row.redirect_uri,
            {"error": "access_denied", "state": row.state, "iss": base_url(request)},
        )
        return {"redirect_to": location}
    client = await get_client(db, row.client_id)
    if client is None or row.redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="invalid_client_or_redirect_uri")
    response = await _issue_authorization_code(
        request=request,
        db=db,
        user=current_user,
        response_type="code",
        client_id=row.client_id,
        redirect_uri=row.redirect_uri,
        state=row.state,
        scope=row.scope,
        code_challenge=row.code_challenge,
        code_challenge_method=row.code_challenge_method,
        resource=row.resource,
        nonce=row.nonce,
    )
    return {"redirect_to": response.headers.get("location")}


async def _issue_tokens(
    *,
    db: AsyncSession,
    client_id: str,
    user_id: str,
    scope: str,
    resource: str,
    issuer: str,
    parent_token_id: Optional[str] = None,
    nonce: Optional[str] = None,
) -> dict[str, Any]:
    now = int(utc_now().timestamp())
    signing_key = await get_active_signing_key(db)
    access_id = str(uuid6.uuid7())
    access_token = sign_oauth_jwt(
        {
            "iss": issuer,
            "sub": user_id,
            "aud": resource,
            "resource": resource,
            "client_id": client_id,
            "scope": scope,
            "token_type": ACCESS_KIND,
            "jti": access_id,
            "iat": now,
            "exp": now + int(OAUTH_ACCESS_TTL.total_seconds()),
        },
        signing_key,
    )
    db.add(
        OAuthToken(
            id=access_id,
            token_hash=sha256_hex(access_token),
            token_type=ACCESS_KIND,
            client_id=client_id,
            user_id=user_id,
            scope=scope,
            resource=resource,
            expires_at=utc_now() + OAUTH_ACCESS_TTL,
            parent_token_id=parent_token_id,
        )
    )
    refresh_token = random_token(48)
    db.add(
        OAuthToken(
            id=str(uuid6.uuid7()),
            token_hash=sha256_hex(refresh_token),
            token_type=REFRESH_KIND,
            client_id=client_id,
            user_id=user_id,
            scope=scope,
            resource=resource,
            expires_at=utc_now() + OAUTH_REFRESH_TTL,
            parent_token_id=access_id,
        )
    )
    response: dict[str, Any] = {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": int(OAUTH_ACCESS_TTL.total_seconds()),
        "refresh_token": refresh_token,
        "scope": scope,
    }
    user = await db.get(User, user_id)
    if "openid" in scope.split() and user is not None:
        id_claims: dict[str, Any] = {
            "iss": issuer,
            "sub": user.id,
            "aud": client_id,
            "iat": now,
            "exp": now + int(OAUTH_ACCESS_TTL.total_seconds()),
            "preferred_username": user.username,
        }
        if nonce:
            id_claims["nonce"] = nonce
        response["id_token"] = sign_oauth_jwt(id_claims, signing_key)
    await db.commit()
    return response


async def _authorization_code_grant(
    request: Request,
    db: AsyncSession,
    client: OAuthClient,
    form: dict[str, Any],
    canonical: str,
) -> dict[str, Any]:
    """Exchange an authorization code for tokens after validating PKCE."""
    code = form.get("code")
    redirect_uri = form.get("redirect_uri")
    verifier = form.get("code_verifier")
    if not code or not redirect_uri or not verifier:
        raise HTTPException(status_code=400, detail="invalid_request")
    code_hash = sha256_hex(code)
    row = (
        await db.execute(
            select(OAuthAuthorizationCode).where(OAuthAuthorizationCode.code_hash == code_hash)
        )
    ).scalar_one_or_none()
    if row is None or row.client_id != client.client_id or row.consumed_at is not None:
        raise HTTPException(status_code=400, detail="invalid_grant")
    expires_at = normalize_utc(row.expires_at)
    if (expires_at and expires_at < utc_now()) or row.redirect_uri != redirect_uri:
        raise HTTPException(status_code=400, detail="invalid_grant")
    if not verify_pkce_s256(verifier, row.code_challenge):
        raise HTTPException(status_code=400, detail="invalid_grant")
    consume = await db.execute(
        update(OAuthAuthorizationCode)
        .where(
            OAuthAuthorizationCode.id == row.id,
            OAuthAuthorizationCode.consumed_at.is_(None),
        )
        .values(consumed_at=utc_now())
    )
    if (consume.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=400, detail="invalid_grant")
    requested_resource = form.get("resource") or row.resource
    resource = validate_resource(str(requested_resource) if requested_resource else None, canonical)
    return await _issue_tokens(
        db=db,
        client_id=client.client_id,
        user_id=row.user_id,
        scope=row.scope,
        resource=resource,
        issuer=base_url(request),
        nonce=row.nonce,
    )


async def _refresh_token_grant(
    request: Request,
    db: AsyncSession,
    client: OAuthClient,
    form: dict[str, Any],
    canonical: str,
) -> dict[str, Any]:
    """Rotate a refresh token into a fresh access/refresh token pair."""
    refresh_token = form.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=400, detail="invalid_request")
    row = (
        await db.execute(
            select(OAuthToken).where(
                OAuthToken.token_hash == sha256_hex(refresh_token),
                OAuthToken.token_type == REFRESH_KIND,
            )
        )
    ).scalar_one_or_none()
    if row is None or row.client_id != client.client_id or row.revoked_at is not None:
        raise HTTPException(status_code=400, detail="invalid_grant")
    expires_at = normalize_utc(row.expires_at)
    if expires_at and expires_at < utc_now():
        raise HTTPException(status_code=400, detail="invalid_grant")
    requested_resource = form.get("resource") or row.resource
    resource = validate_resource(str(requested_resource) if requested_resource else None, canonical)
    revoke = await db.execute(
        update(OAuthToken)
        .where(OAuthToken.id == row.id, OAuthToken.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    if (revoke.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=400, detail="invalid_grant")
    return await _issue_tokens(
        db=db,
        client_id=client.client_id,
        user_id=row.user_id,
        scope=row.scope,
        resource=resource,
        issuer=base_url(request),
        parent_token_id=row.id,
    )


@router.post("/oauth/token")
async def oauth_token(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Issue OAuth tokens for authorization-code and refresh-token grants."""
    await _require_internal_oauth_enabled(db)
    form_data = await request.form()
    form = {
        key: (value if isinstance(value, str) else str(value)) for key, value in form_data.items()
    }
    client_id, client_secret = extract_client_auth(request, form)
    if not client_id:
        raise HTTPException(status_code=400, detail="invalid_client")
    client = await get_client(db, client_id)
    if client is None or not client_secret_ok(client, client_secret):
        raise HTTPException(status_code=401, detail="invalid_client")
    canonical = canonical_resource(request)
    grant_type = form.get("grant_type")
    if grant_type == "authorization_code":
        return await _authorization_code_grant(request, db, client, form, canonical)
    if grant_type == "refresh_token":
        return await _refresh_token_grant(request, db, client, form, canonical)
    raise HTTPException(status_code=400, detail="unsupported_grant_type")
