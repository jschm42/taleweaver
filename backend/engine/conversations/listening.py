"""Whether the player can listen right now: two characters here who can talk with each other.

Read from the live world for every sheet, never remembered: characters come and go between two
player messages (scene change, recruiting, routines, scripts, a fight).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.conversations.chatter import can_chat
from backend.engine.party.companion_config import companion_config
from backend.engine.party.party_state import read_party
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity


def quiet_companion_id(entity_states: Any, npcs: list[Any]) -> str:
    """The active companion when its banter level is QUIET (it never starts a talk)."""
    active = read_party(entity_states).active_id or ""
    row = next((n for n in npcs if str(n.id).upper() == active.upper()), None)
    config = companion_config(
        row.metadata_json if row and isinstance(row.metadata_json, dict) else {}
    )
    return active if config and config.banter == "QUIET" else ""


def _live_npc(row: WorldEntity, entity_states: dict[str, Any]) -> SimpleNamespace:
    """What ``can_chat`` needs, with the session overrides; the row itself stays untouched."""
    override = entity_states.get(row.id)
    live = override if isinstance(override, dict) else {}
    return SimpleNamespace(
        id=row.id,
        entity_type=row.entity_type,
        npc_type=row.npc_type,
        metadata_json=row.metadata_json,
        current_scene_id=live.get("current_scene_id", row.current_scene_id),
        is_hidden=live.get("is_hidden", row.is_hidden),
        is_defeated=bool(live.get("is_defeated", False)),
    )


async def can_listen(db: AsyncSession, state: SessionState) -> bool:
    """True when at least two characters in the player's scene can hold a conversation."""
    res = await db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == state.session_id,
            WorldEntity.entity_type == "NPC",
            WorldEntity.is_in_inventory.is_(False),
        )
    )
    entity_states = state.entity_states or {}
    npcs = [_live_npc(row, entity_states) for row in res.scalars().all()]
    quiet = quiet_companion_id(entity_states, npcs)
    scene_id = str(state.current_scene_id or "")
    here = [n for n in npcs if str(n.current_scene_id or "") == scene_id]
    return sum(can_chat(npc, quiet) for npc in here) >= 2
