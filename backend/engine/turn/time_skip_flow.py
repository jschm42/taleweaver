"""``/time_skip <item> | <duration>``: an item lets time pass or turns it back.

A bed, a shady tree, a campfire or an hourglass (item type ``TIME_SKIP``) offers ready-made
durations and, if the author allows it, a free choice within a range. This module checks the item
and the choice; ``rest_flow.rest_for`` moves the clock and narrates.

Spec: docs/specs/resting.md.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select

from backend.engine.interaction.action_guard_flow import check_item_action_guard
from backend.engine.interaction.item_resource_flow import check_and_spend_item_resource
from backend.engine.rules.container_contents import contained_item_ids
from backend.engine.rules.game_clock import get_elapsed_ticks
from backend.engine.rules.rest_time import can_rest
from backend.engine.rules.resting import (
    chosen_skip,
    is_time_skip_type,
    rest_settings,
    session_skip_clock,
    time_skip_of,
)
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.turn.rest_flow import OPEN_CHOICE, RestSource, refuse, rest_for
from backend.engine.turn.turn_pass_flow import sse_role_message
from backend.models.world_entity import WorldEntity

TIME_SKIP_COMMAND = "/time_skip"

CLOCK_STANDS = "Time stands still right now."
IN_COMBAT = "Not while you are fighting."
NO_ITEM = "There is nothing like that here to pass the time with."
NOT_OFFERED = "That time is not on offer here."
RESTING_OFF = "Resting is not possible in this adventure."
STORY_START = "Time cannot go back any further."


@dataclass(frozen=True)
class _Skip:
    """A checked choice: the signed ticks and the item behind them."""

    ticks: int
    source: RestSource
    messages: list[Any]


def is_time_skip_command(user_msg: str) -> bool:
    return (user_msg or "").strip().partition(" ")[0].lower() == TIME_SKIP_COMMAND


def _refusal(manager: Any) -> str:
    states = manager.state.entity_states
    clock = session_skip_clock(manager.state, manager.adventure)
    if manager._has_combat_phase():
        return IN_COMBAT
    if pending_dialog(states):
        return OPEN_CHOICE
    if not rest_settings(clock.time_config).enabled:
        return RESTING_OFF
    return "" if can_rest(manager.adventure, states) else CLOCK_STANDS


async def _find_item(manager: Any, hint: str) -> Optional[WorldEntity]:
    """The TIME_SKIP item with this id or name that is in the scene or carried."""
    wanted = hint.strip().lower()
    rows = await manager.db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == manager.game_id, WorldEntity.entity_type == "OBJECT"
        )
    )
    items = list(rows.scalars().all())
    states = manager.state.entity_states or {}
    inside = contained_item_ids(
        [
            {
                "id": item.id,
                "item_type": item.item_type,
                "inventory": (states.get(item.id) or {}).get("inventory", item.inventory),
            }
            for item in items
        ]
    )
    return next(
        (
            item
            for item in items
            if wanted in (item.id.lower(), (item.name or "").lower())
            and is_time_skip_type(item.item_type)
            and item.id not in inside
            and manager.interactions.item_in_reach(item, states)
        ),
        None,
    )


async def _check(manager: Any, user_msg: str) -> tuple[Optional[_Skip], str]:
    """The checked choice, or the reason why nothing happens."""
    hint, _, duration = user_msg.strip()[len(TIME_SKIP_COMMAND) :].partition("|")
    refusal = _refusal(manager)
    item = None if refusal else await _find_item(manager, hint)
    if item is None:
        return None, refusal or NO_ITEM
    config = time_skip_of(item) or {}
    ticks, label = chosen_skip(
        config, duration, session_skip_clock(manager.state, manager.adventure)
    )
    if not ticks:
        return None, NOT_OFFERED
    if ticks < 0 and get_elapsed_ticks(manager.state) <= 0:
        return None, STORY_START
    allowed, reason = await check_item_action_guard(manager, item, "use")
    if not allowed:
        return None, reason or NOT_OFFERED
    spent = await check_and_spend_item_resource(manager, item)
    if not spent["allowed"]:
        return None, str(spent["message"])
    source = RestSource(item.id, item.name or item.id, label, config["effects"])
    return _Skip(ticks, source, spent["extra_messages"]), ""


async def handle_time_skip(
    manager: Any, user_msg: str, language: str | None = None
) -> AsyncGenerator[str]:
    """Runs ``/time_skip <item> | <duration>``: checks, moves the clock, then narrates."""
    skip, refusal = await _check(manager, user_msg)
    if skip is None:
        async for chunk in refuse(manager, refusal):
            yield chunk
        return
    await manager._save_chat_message("user", user_msg.strip())
    for message in skip.messages:
        yield sse_role_message(message)
    async for chunk in rest_for(manager, skip.ticks, language, source=skip.source):
        yield chunk
