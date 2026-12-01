"""Shared helpers for OAuth/OIDC flows."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from backend.core.config import settings

logger = logging.getLogger(__name__)

OAUTH_ACCESS_TTL = timedelta(hours=1)
OAUTH_REFRESH_TTL = timedelta(days=30)
OAUTH_CODE_TTL = timedelta(minutes=5)
OIDC_STATE_TTL = timedelta(minutes=10)


def utc_now() -> datetime:
    return datetime.now(UTC)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def random_token(size: int = 48) -> str:
    return secrets.token_urlsafe(size)


def b64url_no_pad(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def pkce_s256(verifier: str) -> str:
    return b64url_no_pad(hashlib.sha256(verifier.encode("ascii")).digest())


def verify_pkce_s256(verifier: str, challenge: str) -> bool:
    if not verifier or not challenge:
        return False
    return secrets.compare_digest(pkce_s256(verifier), challenge)


def normalize_issuer(issuer: str) -> str:
    return (issuer or "").strip().rstrip("/")


def build_url(base: str, params: dict[str, Any]) -> str:
    clean = {k: v for k, v in params.items() if v is not None and v != ""}
    if not clean:
        return base
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}{urlencode(clean, doseq=True)}"


_JSON_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_JSON_CACHE_TTL = 300


async def fetch_json(
    url: str,
    *,
    timeout: float = 10.0,
    follow_redirects: bool = False,
    max_bytes: int = 1_000_000,
    cache_ttl: int | None = None,
) -> dict[str, Any]:
    now = time.time()
    if cache_ttl:
        cached = _JSON_CACHE.get(url)
        if cached and now - cached[0] < cache_ttl:
            return dict(cached[1])
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=follow_redirects) as client:
        res = await client.get(url, headers={"Accept": "application/json"})
        res.raise_for_status()
        body = res.content
        if len(body) > max_bytes:
            raise ValueError(f"Response too large from {url}")
        data = res.json()
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object from {url}")
        if cache_ttl:
            _JSON_CACHE[url] = (now, dict(data))
        return data


async def discover_oidc(issuer: str) -> dict[str, Any]:
    issuer = normalize_issuer(issuer)
    return await fetch_json(f"{issuer}/.well-known/openid-configuration", cache_ttl=_JSON_CACHE_TTL)


async def discover_oauth_authorization_server(issuer: str) -> dict[str, Any]:
    issuer = normalize_issuer(issuer)
    for url in (
        f"{issuer}/.well-known/oauth-authorization-server",
        f"{issuer}/.well-known/openid-configuration",
    ):
        try:
            return await fetch_json(url, cache_ttl=_JSON_CACHE_TTL)
        except Exception as exc:
            logger.debug("OAuth discovery failed for %s: %s", url, exc)
            continue
    raise ValueError(f"Unable to discover authorization server metadata for {issuer}")


def sign_internal_jwt(payload: dict[str, Any]) -> str:
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_internal_jwt(token: str, *, audience: str | None = None) -> dict[str, Any]:
    options = {"require": ["exp", "iat"]}
    kwargs: dict[str, Any] = {"algorithms": ["HS256"], "options": options}
    if audience:
        kwargs["audience"] = audience
    return jwt.decode(token, settings.SECRET_KEY, **kwargs)
