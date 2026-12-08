"""Shared helpers for OAuth/OIDC flows."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import secrets
import socket
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlparse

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
    # Append to the query string without ever placing parameters in the fragment.
    path, has_fragment, fragment = base.partition("#")
    sep = "&" if "?" in path else "?"
    result = f"{path}{sep}{urlencode(clean, doseq=True)}"
    return f"{result}#{fragment}" if has_fragment else result


_JSON_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_JSON_CACHE_TTL = 300


def _cache_get(url: str, cache_ttl: int | None) -> dict[str, Any] | None:
    if not cache_ttl:
        return None
    cached = _JSON_CACHE.get(url)
    if cached and time.time() - cached[0] < cache_ttl:
        return dict(cached[1])
    return None


def _cache_put(url: str, data: dict[str, Any], cache_ttl: int | None) -> None:
    if cache_ttl:
        _JSON_CACHE[url] = (time.time(), dict(data))


async def _read_json_response(res: httpx.Response, *, url: str, max_bytes: int) -> dict[str, Any]:
    """Read a streamed response while enforcing the byte cap."""
    res.raise_for_status()
    chunks: list[bytes] = []
    size = 0
    async for chunk in res.aiter_bytes():
        size += len(chunk)
        if size > max_bytes:
            raise ValueError(f"Response too large from {url}")
        chunks.append(chunk)
    data = json.loads(b"".join(chunks))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return data


def _parse_json_bytes(body: bytes, *, url: str, max_bytes: int) -> dict[str, Any]:
    if len(body) > max_bytes:
        raise ValueError(f"Response too large from {url}")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return data


async def _fetch_json(client: httpx.AsyncClient, url: str, max_bytes: int) -> dict[str, Any]:
    """Fetch JSON, streaming the body when the client supports it."""
    if not hasattr(client, "send"):
        res = await client.get(url, headers={"Accept": "application/json"})
        res.raise_for_status()
        return _parse_json_bytes(res.content, url=url, max_bytes=max_bytes)
    request = client.build_request("GET", url, headers={"Accept": "application/json"})
    res = await client.send(request, stream=True)
    try:
        return await _read_json_response(res, url=url, max_bytes=max_bytes)
    finally:
        await res.aclose()


async def fetch_json(
    url: str,
    *,
    timeout: float = 10.0,
    follow_redirects: bool = False,
    max_bytes: int = 1_000_000,
    cache_ttl: int | None = None,
) -> dict[str, Any]:
    cached = _cache_get(url, cache_ttl)
    if cached is not None:
        return cached
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=follow_redirects) as client:
        data = await _fetch_json(client, url, max_bytes)
    _cache_put(url, data, cache_ttl)
    return data


def _is_disallowed_address(address: ipaddress._BaseAddress) -> bool:
    return bool(
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


async def resolve_public_address(hostname: str) -> str | None:
    """Resolve a hostname off the event loop and return one public IP.

    Returning a concrete address lets callers pin the connection so a DNS
    rebinding between validation and fetch cannot reach a private network.
    """
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except OSError:
        return None
    chosen: str | None = None
    for info in infos:
        ip_text = str(info[4][0]).split("%", 1)[0]
        try:
            address = ipaddress.ip_address(ip_text)
        except ValueError:
            return None
        if _is_disallowed_address(address):
            return None
        if chosen is None:
            chosen = ip_text
    return chosen


def is_public_https_url(value: str) -> bool:
    """Return True for an HTTPS URL that cannot address a local host by name."""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.fragment:
        return False
    if parsed.username or parsed.password:
        return False
    hostname = (parsed.hostname or "").lower()
    return bool(hostname and hostname != "localhost" and not hostname.endswith(".local"))


def _pinned_url(parsed, address: str) -> str:
    host = f"[{address}]" if ":" in address else address
    netloc = f"{host}:{parsed.port}" if parsed.port else host
    return parsed._replace(netloc=netloc).geturl()


async def fetch_public_json(
    url: str,
    *,
    timeout: float = 10.0,
    max_bytes: int = 65_536,
    cache_ttl: int | None = 300,
) -> dict[str, Any]:
    """Fetch JSON from a public HTTPS URL, pinning the validated address.

    Used for unauthenticated, attacker-controllable documents such as Client
    ID Metadata Documents. Only the resolved public IP is contacted; the
    original hostname is kept for the ``Host`` header and TLS SNI so
    certificate validation still applies.
    """
    if not is_public_https_url(url):
        raise ValueError(f"Refusing non-public URL: {url}")
    cached = _cache_get(url, cache_ttl)
    if cached is not None:
        return cached
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    address = await resolve_public_address(hostname)
    if address is None:
        raise ValueError(f"Could not resolve a public address for {hostname}")
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        request = client.build_request(
            "GET",
            _pinned_url(parsed, address),
            headers={"Host": parsed.netloc, "Accept": "application/json"},
            extensions={"sni_hostname": hostname},
        )
        res = await client.send(request, stream=True)
        try:
            data = await _read_json_response(res, url=url, max_bytes=max_bytes)
        finally:
            await res.aclose()
    _cache_put(url, data, cache_ttl)
    return data


async def discover_oidc(issuer: str) -> dict[str, Any]:
    issuer = normalize_issuer(issuer)
    return await fetch_json(f"{issuer}/.well-known/openid-configuration", cache_ttl=_JSON_CACHE_TTL)


async def discover_oauth_authorization_server(issuer: str) -> dict[str, Any]:
    issuer = normalize_issuer(issuer)
    for suffix in (
        "/.well-known/oauth-authorization-server",
        "/.well-known/openid-configuration",
    ):
        try:
            return await fetch_json(f"{issuer}{suffix}", cache_ttl=_JSON_CACHE_TTL)
        except Exception as exc:
            logger.debug("OAuth discovery failed for %s: %s", suffix, type(exc).__name__)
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
