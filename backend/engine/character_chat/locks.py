"""In-process concurrency lock per character chat (one reply at a time)."""

from __future__ import annotations

import asyncio

_active_chats: set[str] = set()
_guard = asyncio.Lock()


async def try_acquire_chat_lock(chat_id: str) -> bool:
    """Return True if ``chat_id`` is now locked for generation, False if already busy."""
    async with _guard:
        if chat_id in _active_chats:
            return False
        _active_chats.add(chat_id)
        return True


async def release_chat_lock(chat_id: str) -> None:
    """Release the generation lock for ``chat_id``."""
    async with _guard:
        _active_chats.discard(chat_id)
