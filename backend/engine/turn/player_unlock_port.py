"""Port for unlocking an exit or container exactly like the player's unlock endpoints.

The Play-Agent (``engine/agent/agent_actions.py``) unlocks through
``GameTurnManager._unlock_like_player``, so its unlocks keep the endpoints' checks, XP and
messages. The endpoints live in the API layer, which the engine never imports, so the API
registers its implementation here on import (``api/routes/adventures/player_unlocks.py``).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

PlayerUnlocker = Callable[[Any, str, str, str | None, str | None], Awaitable[None]]

_unlocker: PlayerUnlocker | None = None


def register_player_unlocker(unlocker: PlayerUnlocker) -> None:
    """Installs the API layer's unlocker (called once when the routes are imported)."""
    global _unlocker  # noqa: PLW0603 - a single process-wide port
    _unlocker = unlocker


async def unlock_like_player(
    manager: Any, kind: str, target_id: str, item_id: str | None, code: str | None
) -> None:
    """``kind`` is ``exit`` or ``container``; code wins over item, else the guard expression."""
    if _unlocker is None:
        raise RuntimeError("No player unlocker registered; import backend.api.routes first.")
    await _unlocker(manager, kind, target_id, item_id, code)
