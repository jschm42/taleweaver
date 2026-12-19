"""Downloads the files of one library entry and zips them."""

from __future__ import annotations

import asyncio
import io
import zipfile
from typing import Any

import httpx

from backend.services.library_core.remote_index import LibraryError, RemoteIndexService

FETCH_CONCURRENCY = 8
CHUNK_SIZE = 64 * 1024
_FETCH_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class _ByteBudget:
    """Shared download cap across all files of one entry (disk/memory-fill guard)."""

    def __init__(self, limit: int, label: str) -> None:
        self.limit = limit
        self.label = label
        self.used = 0

    def take(self, size: int) -> None:
        self.used += size
        if self.used > self.limit:
            raise LibraryError(f"{self.label} exceeds the {self.limit} byte download limit")


async def _fetch_file(client: httpx.AsyncClient, url: str, name: str, budget: _ByteBudget) -> bytes:
    chunks: list[bytes] = []
    async with client.stream("GET", url, follow_redirects=False) as response:
        if response.status_code != httpx.codes.OK:
            raise LibraryError(f"{name}: HTTP {response.status_code}")
        async for chunk in response.aiter_bytes(CHUNK_SIZE):
            budget.take(len(chunk))
            chunks.append(chunk)
    return b"".join(chunks)


async def fetch_folder(
    service: RemoteIndexService[Any], folder: str, files: list[str], *, limit: int, label: str
) -> dict[str, bytes]:
    """Every file of ``folder`` in the source of ``service``; the first failure aborts the rest."""
    budget = _ByteBudget(limit, label)
    semaphore = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def fetch_one(client: httpx.AsyncClient, path: str) -> bytes:
        async with semaphore:
            return await _fetch_file(client, service.url(folder, path), f"{folder}/{path}", budget)

    async with service.client(_FETCH_TIMEOUT) as client:
        tasks = [asyncio.ensure_future(fetch_one(client, path)) for path in files]
        try:
            contents = await asyncio.gather(*tasks)
        except httpx.HTTPError as exc:
            raise LibraryError(f"download failed: {exc.__class__.__name__}") from exc
        finally:
            for task in tasks:
                task.cancel()
    return dict(zip(files, contents, strict=True))


def zip_files(files: dict[str, bytes], manifest_name: str) -> bytes:
    """One archive with the manifest first, like every exported bundle."""
    names = sorted(files, key=lambda name: (name != manifest_name, name))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, files[name])
    return buffer.getvalue()
