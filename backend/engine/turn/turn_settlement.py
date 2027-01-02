"""What happens between the rule check (Pass 1.5) and the narration (Pass 2).

The validated outcome is applied; now item handovers, interaction triggers, scripts, progress,
the in-game turn boundary, daily routines and NPC conversations react to it.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from backend.engine.conversations.npc_conversation_flow import (
    plan_conversation_beat,
    spread_session_gossip,
)
from backend.engine.interaction.handover_flow import apply_item_handovers, handover_recipients
from backend.engine.interaction.interaction_targets import interacted_entity_ids
from backend.engine.interaction.item_stack_flow import settle_and_notify
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.turn.attitude_flow import settle_reactions
from backend.engine.turn.authored_check_flow import run_check_scripts
from backend.engine.turn.interaction_hooks import fire_interact_triggers
from backend.engine.turn.npc_pool_flow import prepare_npc_pool
from backend.engine.turn.npc_routine_flow import prepare_routines
from backend.engine.turn.open_turn import mark_applying
from backend.engine.turn.out_of_turn_progress import apply_out_of_turn_progress
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.turn_pass_flow import (
    advance_in_game_turn,
    crossed_turn_boundary,
    sse_role_message,
    turn_anchor,
)


async def _run_interactions(
    manager: Any,
    script_runner: Any,
    game_event: Any,
    user_msg: str,
    rule_violations: list[str],
    interacted_ids: list[str],
) -> AsyncGenerator[str]:
    """Fires the on_interact triggers; ``interacted_ids`` receives what the player touched."""
    # Entity interactions: scripted and inline on_interact triggers. Runs in every rule
    # mode; without the mechanics pass only entities named in the message count. An
    # arrival or opening narration only describes the scene: the player touched nothing.
    try:
        found = (
            []
            if manager.arrival_narration
            else await interacted_entity_ids(
                manager.db,
                manager.state,
                user_msg,
                [ue.entity_id for ue in getattr(game_event, "updated_entities", None) or []],
            )
        )
        recipients = handover_recipients(game_event)
        interacted_ids.extend(i for i in found if str(i).upper() not in recipients)
        for entity_id in interacted_ids:
            sys_msgs, rejected = await fire_interact_triggers(
                manager, script_runner, entity_id, game_event
            )
            rule_violations.extend(rejected)
            for sm in sys_msgs:
                yield sse_role_message(sm)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)


async def _run_logic_pass_scripts(
    manager: Any, script_runner: Any, game_event: Any, rule_violations: list[str]
) -> AsyncGenerator[str]:
    # Logic-pass completion scripts (on_logic_pass_done)
    if not script_runner.scripts:
        return
    try:
        script_ctx = await manager._build_script_context()
        cs_logic = script_runner.run_trigger("on_logic_pass_done", script_ctx)
        if cs_logic.has_changes:
            rule_violations.extend(cs_logic.rejected_actions)
            sys_msgs = await manager._apply_script_changeset(cs_logic, game_event)
            for sm in sys_msgs:
                yield sse_role_message(sm)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)


async def _advance_progress(
    manager: Any, script_runner: Any, game_event: Any
) -> AsyncGenerator[str]:
    # The scripts above ran after the logic pass evaluated quests, awards and sequences;
    # re-check so what they changed (e.g. a console setting a quest variable) counts now.
    try:
        progress_msgs, _status = await apply_out_of_turn_progress(manager)
        for pm in progress_msgs:
            yield sse_role_message(pm)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)

    # In-game turn: only a scene or sequence change advances time, ticks, and turn scripts.
    turn_advanced = crossed_turn_boundary(manager.state, manager._turn_anchor)
    if turn_advanced:
        async for turn_event in advance_in_game_turn(manager, script_runner, game_event):
            yield turn_event
        manager._turn_anchor = turn_anchor(manager.state)
        await spread_session_gossip(manager)


async def _settle_items(manager: Any, game_event: Any) -> AsyncGenerator[str]:
    # Item handovers Pass 1 reported (given_items): move the items, fire receive triggers.
    # Before the interaction triggers: the handover is the interaction with the recipient,
    # so its receive trigger (e.g. a choice dialog) is not pre-empted by on_interact.
    try:
        async for handover_event in apply_item_handovers(manager, game_event):
            yield handover_event
        # Picked up, used and handed over stacks: one pile each, then their triggers.
        for message in await settle_and_notify(manager):
            yield sse_role_message(message)
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)


async def settle_logic_pass(
    manager: Any,
    script_runner: Any,
    game_event: Any,
    user_msg: str,
    rule_violations: list[str],
    routine_notes: list[str],
) -> AsyncGenerator[str]:
    """Streams the messages of all reactions; ``routine_notes`` receives narration reminders."""
    # From here on scripts run: a retry of this turn must not run them again.
    mark_applying(manager.state)
    # The author's reaction to a check of this message, before anything reads its outcome.
    for message in await run_check_scripts(manager, game_event):
        yield message
    async for message in _settle_items(manager, game_event):
        yield message

    interacted_ids: list[str] = []
    async for event in _run_interactions(
        manager, script_runner, game_event, user_msg, rule_violations, interacted_ids
    ):
        yield event
    async for event in _run_logic_pass_scripts(manager, script_runner, game_event, rule_violations):
        yield event
    async for event in _advance_progress(manager, script_runner, game_event):
        yield event

    for message in await settle_reactions(manager, script_runner, game_event, interacted_ids):
        yield message

    # NPCs that return from a defeat or despawn, then daily routines: who comes, who has to go, and everyone elsewhere is in place.
    routine_notes.extend(await prepare_npc_pool(manager))
    routine_notes.extend(await prepare_routines(manager, interacted_ids))

    # NPC conversations: whether present NPCs talk with each other in this narration.
    try:
        async for beat_event in plan_conversation_beat(manager, interacted_ids):
            yield beat_event
    except GameOverError as goe:
        await end_or_respawn(manager, goe, game_event)
