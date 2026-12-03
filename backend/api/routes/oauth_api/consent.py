"""App-facing OAuth consent endpoints, mounted under ``/api``.

The browser-facing ``/oauth/authorize`` endpoint cannot see the app's Bearer
token, so it creates an unbound pending request. The authenticated SPA binds
that request to the current user here before showing the consent screen.
"""

from __future__ import annotations

import secrets
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.oauth_api.common import base_url
from backend.api.routes.oauth_api.flows import (
    _issue_authorization_code,
    _require_internal_oauth_enabled,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.mcp_settings import normalize_utc
from backend.core.oauth_common import build_url, sha256_hex, utc_now
from backend.models.oauth_pending import OAuthPendingAuthorization
from backend.models.user import User

router = APIRouter(tags=["OAuth"])


def _pending_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Pending authorization not found")


async def _load_pending(
    db: AsyncSession, request_id: str, current_user: User
) -> OAuthPendingAuthorization:
    """Load a pending request and bind it to the current user if unbound."""
    row = (
        await db.execute(
            select(OAuthPendingAuthorization).where(
                OAuthPendingAuthorization.request_hash == sha256_hex(request_id)
            )
        )
    ).scalar_one_or_none()
    expires_at = normalize_utc(row.expires_at) if row else None
    if row is None or row.consumed_at is not None or (expires_at and expires_at < utc_now()):
        raise _pending_not_found()
    if row.user_id is None:
        row.user_id = current_user.id
        await db.commit()
    elif row.user_id != current_user.id:
        raise _pending_not_found()
    return row


def _redirect_host(redirect_uri: str) -> str:
    parsed = urlparse(redirect_uri)
    return parsed.netloc or parsed.scheme or redirect_uri


@router.get("/oauth/authorize/pending/{request_id}")
async def oauth_authorize_pending(
    request_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _require_internal_oauth_enabled(db)
    row = await _load_pending(db, request_id, current_user)
    return {
        "request_id": request_id,
        "csrf_token": row.csrf_token,
        "client_id": row.client_id,
        "client_name": row.client_name,
        "redirect_host": _redirect_host(row.redirect_uri),
        "scopes": row.scope.split(),
        "redirect_uri": row.redirect_uri,
        "state": row.state,
    }


async def _consume_pending(db: AsyncSession, row: OAuthPendingAuthorization) -> None:
    """Atomically mark a pending request as decided."""
    consume = await db.execute(
        update(OAuthPendingAuthorization)
        .where(
            OAuthPendingAuthorization.id == row.id,
            OAuthPendingAuthorization.consumed_at.is_(None),
        )
        .values(consumed_at=utc_now())
    )
    if (consume.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=400, detail="invalid_request")


@router.post("/oauth/authorize/decision")
async def oauth_authorize_decision(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _require_internal_oauth_enabled(db)
    body = await request.json()
    request_id = str(body.get("request_id") or "")
    csrf_token = str(body.get("csrf_token") or "")
    approve = bool(body.get("approve"))
    if not request_id or not csrf_token:
        raise HTTPException(status_code=400, detail="invalid_request")
    row = await _load_pending(db, request_id, current_user)
    if not secrets.compare_digest(row.csrf_token, csrf_token):
        raise HTTPException(status_code=403, detail="invalid_csrf")
    await _consume_pending(db, row)
    if not approve:
        location = build_url(
            row.redirect_uri,
            {"error": "access_denied", "state": row.state, "iss": base_url(request)},
        )
        await db.commit()
        return {"redirect_to": location}
    client = await _issue_authorization_code(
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
    return {"redirect_to": client.headers.get("location")}
