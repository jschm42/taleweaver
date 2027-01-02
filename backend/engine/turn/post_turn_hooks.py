"""Deterministic checks that run once a turn has been resolved, right before its final event.

* Special attack unlocks (item / scene / defeated NPC / guard expression rules).
* NPC attack triggers ("attack on sight", configured attack rules, script ``attack()`` calls).

When a hook changes state, the turn's ``final`` SSE payload is refreshed so the client
sees the new sheet and, if an NPC attacked, the combat dialog.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING, Any

from fastapi.encoders import jsonable_encoder

from backend.engine.interaction.item_stack_flow import settle_and_notify
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.turn_pass_flow import sse_role_message

if TYPE_CHECKING:
    from backend.engine.turn.turn_manager import GameTurnManager

logger = logging.getLogger(__name__)

FINAL_PREFIX = "event: final\ndata: "


def _parse_final(chunk: str) -> dict[str, Any] | None:
    if not chunk.startswith(FINAL_PREFIX):
        return None
    try:
        data = json.loads(chunk[len(FINAL_PREFIX) :].strip())
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def with_llm_usage(chunk: str, usage: dict[str, Any]) -> str:
    """Adds the turn's token usage to its final event; other events pass through unchanged."""
    data = _parse_final(chunk)
    if data is None:
        return chunk
    return f"{FINAL_PREFIX}{json.dumps({**data, 'llm_usage': usage})}\n\n"


class PostTurnHooks:
    """Runs unlock and NPC aggression checks for one turn."""

    def __init__(self, manager: GameTurnManager) -> None:
        self.manager = manager

    def _ready(self) -> bool:
        m = self.manager
        return bool(
            getattr(m, "state", None)
            and getattr(m, "avatar", None)
            and getattr(m, "adventure", None)
        )

    async def _collect_messages(self) -> list[str]:
        combat = self.manager.combat
        messages = [*await self._settle_stacks(), *await combat.check_special_unlocks()]
        attack_msg = await combat.check_npc_attack_triggers()
        if attack_msg:
            messages.append(attack_msg)
        return messages

    async def _settle_stacks(self) -> list[str]:
        """Whatever else changed a carried stack this turn (loot, combat, late scripts)."""
        try:
            return await settle_and_notify(self.manager)
        except GameOverError as goe:
            await end_or_respawn(self.manager, goe)
            return []

    async def run_checks(self) -> list[str]:
        """Runs the hooks outside a streamed turn (e.g. after a dialog choice)."""
        if not self._ready():
            return []
        return await self._collect_messages()

    async def process_final(self, chunk: str) -> AsyncGenerator[str]:
        """Yields hook messages followed by the (possibly refreshed) final event."""
        data = _parse_final(chunk)
        if data is None or not self._ready():
            yield chunk
            return
        try:
            messages = await self._collect_messages()
        except Exception:
            logger.exception("[Turn %s] Post-turn hooks failed", self.manager.game_id)
            yield chunk
            return
        if not messages:
            yield chunk
            return

        for msg in messages:
            yield sse_role_message(msg)
        yield await self._refreshed_final(data)

    async def _refreshed_final(self, data: dict[str, Any]) -> str:
        m = self.manager
        await m.db.commit()
        combat_snap = AdventureLogic.get_combat_snapshot(m.state)
        data.update(
            {
                "sheet": await AdventureLogic.build_sheet_snapshot(m.avatar, m.state, m.db),
                "entities": await AdventureLogic.build_session_entities(m.db, m.state),
                "combat": combat_snap
                if combat_snap and combat_snap.get("active")
                else data.get("combat"),
            }
        )
        return f"{FINAL_PREFIX}{json.dumps(jsonable_encoder(data))}\n\n"
