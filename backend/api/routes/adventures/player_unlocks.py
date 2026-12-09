"""Unlock an exit or a container exactly like the player's unlock endpoints do.

The Play-Agent (``engine/agent/agent_actions.py``) reaches this through
``GameTurnManager._unlock_like_player`` and the port ``engine/turn/player_unlock_port.py``,
where this module registers itself on import, so its unlocks keep the endpoints' checks,
XP and messages without the engine importing the route module.
"""

from __future__ import annotations

from typing import Any

from backend.api.routes.adventures import gameplay
from backend.engine.turn.player_unlock_port import register_player_unlocker


async def _exit(manager: Any, exit_id: str, item_id: str | None, code: str | None) -> None:
    common = {"db": manager.db, "current_user": manager.user}
    if code:
        payload = gameplay.ExitUnlockCodeRequest(code=code)
        await gameplay.unlock_exit_with_code(manager.game_id, exit_id, payload, **common)
    elif item_id:
        payload_item = gameplay.ExitUnlockItemRequest(item_id=item_id)
        await gameplay.unlock_exit_with_item(manager.game_id, exit_id, payload_item, **common)
    else:
        await gameplay.unlock_exit(manager.game_id, exit_id, **common)


async def _container(manager: Any, entity_id: str, item_id: str | None, code: str | None) -> None:
    common = {"db": manager.db, "current_user": manager.user}
    if code:
        payload = gameplay.ContainerUnlockCodeRequest(code=code)
        await gameplay.unlock_container_with_code(manager.game_id, entity_id, payload, **common)
    elif item_id:
        payload_item = gameplay.ContainerUnlockItemRequest(item_id=item_id)
        await gameplay.unlock_container_with_item(
            manager.game_id, entity_id, payload_item, **common
        )
    else:
        await gameplay.unlock_container(manager.game_id, entity_id, **common)


_UNLOCKERS = {"exit": _exit, "container": _container}


async def unlock_like_player(
    manager: Any, kind: str, target_id: str, item_id: str | None, code: str | None
) -> None:
    """``kind`` is ``exit`` or ``container``; code wins over item, else the guard expression."""
    await _UNLOCKERS[kind](manager, target_id, item_id, code)


register_player_unlocker(unlock_like_player)
