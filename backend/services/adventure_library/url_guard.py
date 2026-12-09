"""SSRF guard for player-added library sources (CWE-918).

A player source is a URL the server fetches on the player's behalf, so it must not reach
the server's own network. :class:`PublicOnlyTransport` resolves the host of every request
and refuses it when any address is not globally routable (loopback, private, link-local,
carrier-grade NAT, reserved). Redirects are never followed by the library code, so a public
host cannot bounce a request inward.

The check and the connection resolve the name separately; a DNS rebinding attacker with a
very short TTL could still slip between them. Built-in and admin sources are trusted and do
not use this transport.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket

import httpx


class BlockedHostError(httpx.ConnectError):
    """The request was refused because its host is not a public address.

    A transport error, so every caller that already handles a failed download handles it.
    """


def _is_public(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.split("%", 1)[0]).is_global
    except ValueError:
        return False


async def public_addresses(host: str, port: int) -> list[str]:
    """Every address ``host`` resolves to; raises when one of them is not public."""
    if _is_public(host):
        return [host]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise OSError(f"{host} is not a public address")
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [str(info[4][0]) for info in infos]
    if not addresses or not all(map(_is_public, addresses)):
        raise OSError(f"{host} resolves to a non-public address")
    return addresses


class PublicOnlyTransport(httpx.AsyncBaseTransport):
    """An HTTP transport that only connects to public hosts."""

    def __init__(self) -> None:
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        port = request.url.port or 443
        try:
            await public_addresses(host, port)
        except OSError as exc:
            raise BlockedHostError(f"blocked host {host}: {exc}", request=request) from exc
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()
