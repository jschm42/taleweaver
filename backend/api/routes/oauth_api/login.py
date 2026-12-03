"""External OIDC login endpoints for the TaleWeaver app."""

from __future__ import annotations

import logging
import secrets
from typing import Any

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.oauth_api.common import auth_settings, base_url, is_safe_redirect_path
from backend.core.auth import create_user_access_token
from backend.core.database import get_db
from backend.core.mcp_settings import normalize_utc
from backend.core.oauth_common import (
    OIDC_STATE_TTL,
    build_url,
    discover_oidc,
    normalize_issuer,
    pkce_s256,
    random_token,
    sha256_hex,
    utc_now,
)
from backend.core.oidc_client import (
    build_authorization_url,
    exchange_code,
    fetch_userinfo,
    link_or_create_user,
    verify_id_token,
)
from backend.core.security import encryption_util
from backend.models.oauth_session import ExternalAuthState
from backend.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()

# Binds the one-time OIDC exchange code to the browser that started the login.
_OIDC_LOGIN_COOKIE = "tw_oidc_login"
_OIDC_COOKIE_PATH = "/api/auth/oidc"
_LOGIN_ERROR_QUERY = "auth_error"


def _login_error(message: str) -> RedirectResponse:
    """Send the browser back to the login page with a readable SSO error."""
    return RedirectResponse(build_url("/login", {_LOGIN_ERROR_QUERY: message}), status_code=302)


async def _oidc_config(db: AsyncSession) -> dict[str, Any]:
    settings_data = await auth_settings(db)
    oidc = settings_data.get("oidc") or {}
    if not oidc.get("enabled"):
        raise HTTPException(status_code=404, detail="OIDC login is not enabled")
    if not oidc.get("pkce_s256", True):
        raise HTTPException(status_code=400, detail="PKCE S256 is required")
    issuer = normalize_issuer(str(oidc.get("issuer_url") or ""))
    if not issuer:
        raise HTTPException(status_code=400, detail="OIDC issuer is not configured")
    return {
        "settings": settings_data,
        "oidc": oidc,
        "meta": await discover_oidc(issuer),
        "issuer": issuer,
    }


@router.get("/auth/oidc/login")
async def oidc_login(request: Request, redirect: str = "/", db: AsyncSession = Depends(get_db)):
    config = await _oidc_config(db)
    state = random_token(24)
    nonce = random_token(24)
    verifier = random_token(64)
    browser_token = random_token(32)
    redirect_to = is_safe_redirect_path(redirect)
    db.add(
        ExternalAuthState(
            state_hash=sha256_hex(state),
            provider="oidc",
            nonce=nonce,
            code_verifier=verifier,
            redirect_to=redirect_to,
            expires_at=utc_now() + OIDC_STATE_TTL,
            exchange_browser_hash=sha256_hex(browser_token),
            metadata_json={"issuer": config["issuer"]},
        )
    )
    await db.commit()
    url = build_authorization_url(
        base_url=base_url(request),
        oidc=config["oidc"],
        meta=config["meta"],
        state=state,
        nonce=nonce,
        challenge=pkce_s256(verifier),
    )
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        _OIDC_LOGIN_COOKIE,
        browser_token,
        max_age=int(OIDC_STATE_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=base_url(request).startswith("https://"),
        path=_OIDC_COOKIE_PATH,
    )
    return response


async def _consume_state(db: AsyncSession, state_row: ExternalAuthState) -> None:
    """Atomically mark an OIDC login state as used."""
    consume = await db.execute(
        update(ExternalAuthState)
        .where(
            ExternalAuthState.id == state_row.id,
            ExternalAuthState.consumed_at.is_(None),
        )
        .values(consumed_at=utc_now())
    )
    if (consume.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Invalid or expired OIDC state")


async def _load_state(db: AsyncSession, state: str) -> ExternalAuthState:
    state_row = (
        await db.execute(
            select(ExternalAuthState).where(ExternalAuthState.state_hash == sha256_hex(state))
        )
    ).scalar_one_or_none()
    expires_at = normalize_utc(state_row.expires_at) if state_row is not None else None
    if (
        state_row is None
        or state_row.consumed_at is not None
        or (expires_at and expires_at < utc_now())
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired OIDC state")
    return state_row


async def _resolve_oidc_claims(
    *,
    request: Request,
    db: AsyncSession,
    config: dict[str, Any],
    state_row: ExternalAuthState,
    code: str,
) -> tuple[dict[str, Any], User]:
    """Exchange the authorization code and resolve the local user."""
    oidc, meta = config["oidc"], config["meta"]
    token_endpoint = meta.get("token_endpoint")
    if not token_endpoint:
        raise ValueError("OIDC metadata missing token_endpoint")
    client_secret = (
        encryption_util.decrypt_key(oidc["client_secret_encrypted"])
        if oidc.get("client_secret_encrypted")
        else None
    )
    token_data = await exchange_code(
        token_endpoint=str(token_endpoint),
        client_id=str(oidc.get("client_id") or ""),
        client_secret=client_secret,
        code=code,
        redirect_uri=f"{base_url(request)}/api/auth/oidc/callback",
        verifier=state_row.code_verifier,
    )
    claims: dict[str, Any] = {}
    if token_data.get("id_token"):
        claims = await verify_id_token(
            id_token=str(token_data["id_token"]),
            meta=meta,
            client_id=str(oidc.get("client_id") or ""),
            nonce=state_row.nonce,
        )
    if not claims:
        claims = await fetch_userinfo(str(token_data.get("access_token") or ""), meta)
    issuer = str(claims.get("iss") or config["issuer"]).rstrip("/")
    if issuer != config["issuer"]:
        raise ValueError("OIDC issuer mismatch")
    user = await link_or_create_user(db, claims, config["issuer"], oidc)
    return claims, user


@router.get("/auth/oidc/callback")
async def oidc_callback(
    request: Request,
    state: str | None = None,
    code: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Handle the provider redirect, including user-facing failures."""
    config = await _oidc_config(db)
    provider_error = request.query_params.get("error")
    if provider_error:
        description = request.query_params.get("error_description") or provider_error
        return _login_error(f"Single sign-on failed: {description[:200]}")
    if not code or not state:
        return _login_error("Single sign-on response was incomplete. Please try again.")

    response_issuer = request.query_params.get("iss")
    if response_issuer and response_issuer.rstrip("/") != config["issuer"]:
        return _login_error("Single sign-on failed: issuer mismatch.")
    if config["meta"].get("authorization_response_iss_parameter_supported") and not response_issuer:
        return _login_error("Single sign-on failed: missing issuer in response.")

    state_row = await _load_state(db, state)
    await _consume_state(db, state_row)
    try:
        _, user = await _resolve_oidc_claims(
            request=request, db=db, config=config, state_row=state_row, code=code
        )
    except (ValueError, jwt.PyJWTError, httpx.HTTPError) as exc:
        logger.warning("OIDC login failed: %s", exc)
        return _login_error("Single sign-on failed. Please try again or contact an administrator.")
    await db.commit()
    await db.refresh(user)
    one_time_code = random_token(32)
    state_row.exchange_code_hash = sha256_hex(one_time_code)
    state_row.exchange_user_id = user.id
    state_row.exchange_expires_at = utc_now() + OIDC_STATE_TTL
    state_row.exchange_consumed_at = None
    await db.commit()
    redirect_to = is_safe_redirect_path(state_row.redirect_to or "/")
    location = build_url(redirect_to, {"oidc_code": one_time_code})
    return RedirectResponse(location, status_code=302)


def _exchange_browser_ok(request: Request, state_row: ExternalAuthState) -> bool:
    expected = state_row.exchange_browser_hash
    if not expected:
        return True
    browser_token = request.cookies.get(_OIDC_LOGIN_COOKIE) or ""
    return bool(browser_token) and secrets.compare_digest(sha256_hex(browser_token), expected)


async def _consume_exchange_code(db: AsyncSession, state_row: ExternalAuthState) -> None:
    consume = await db.execute(
        update(ExternalAuthState)
        .where(
            ExternalAuthState.id == state_row.id,
            ExternalAuthState.exchange_consumed_at.is_(None),
        )
        .values(exchange_consumed_at=utc_now())
    )
    if (consume.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Invalid or expired OIDC exchange code")


@router.post("/auth/oidc/exchange")
async def oidc_exchange(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.json()
    code = str(body.get("code") or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="Missing code")
    state_row = (
        await db.execute(
            select(ExternalAuthState).where(
                ExternalAuthState.exchange_code_hash == sha256_hex(code)
            )
        )
    ).scalar_one_or_none()
    expires_at = normalize_utc(state_row.exchange_expires_at) if state_row else None
    if (
        state_row is None
        or state_row.exchange_consumed_at is not None
        or not state_row.exchange_user_id
        or (expires_at and expires_at < utc_now())
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired OIDC exchange code")
    if not _exchange_browser_ok(request, state_row):
        raise HTTPException(status_code=400, detail="Invalid or expired OIDC exchange code")
    await _consume_exchange_code(db, state_row)
    user = await db.get(User, state_row.exchange_user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User unavailable")
    if user.is_active is False:
        raise HTTPException(
            status_code=403,
            detail="Your account is pending administrator approval.",
        )
    await db.commit()
    response = JSONResponse(
        {"access_token": create_user_access_token(user), "token_type": "bearer"}
    )
    response.delete_cookie(_OIDC_LOGIN_COOKIE, path=_OIDC_COOKIE_PATH)
    return response
