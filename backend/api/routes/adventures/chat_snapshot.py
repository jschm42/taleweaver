"""Building blocks of the session snapshot returned by GET /{game_id}/chat."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.chat_history import HistoryPage, load_history_page
from backend.core.config import settings
from backend.engine.interaction.exit_access_flow import mark_closed_edges
from backend.engine.interaction.map_engine import MapEngine, load_map_exits
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.scene_images import load_scene_image_picker
from backend.engine.turn.out_of_turn_progress import (
    TERMINAL_STATUSES,
)
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.sequence_hooks import (
    completed_since,
    open_sequence_id,
    run_sequence_transition_hooks,
)
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.chat import ChatMessage
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene

logger = logging.getLogger(__name__)


async def load_chat_history(db: AsyncSession, session_id: str) -> list[dict[str, Any]]:
    chat_res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    )
    return [m.to_client_dict() for m in chat_res.scalars().all()]


async def load_snapshot_history(
    db: AsyncSession, session_id: str, limit: int | None
) -> HistoryPage:
    """The whole history, or only the newest ``limit`` messages (the feed loads older on scroll)."""
    if limit is None:
        return HistoryPage(await load_chat_history(db, session_id), False)
    return await load_history_page(db, session_id, limit)


async def load_entity_names(db: AsyncSession, session_id: str) -> dict[str, str]:
    """id -> name of the session's scenes and entities, so texts can show ID references by name."""
    scenes = await db.execute(
        select(WorldScene.id, WorldScene.label).where(WorldScene.session_id == session_id)
    )
    entities = await db.execute(
        select(WorldEntity.id, WorldEntity.name).where(WorldEntity.session_id == session_id)
    )
    return {ref_id: name for ref_id, name in [*scenes, *entities] if ref_id and name}


async def _session_scene_images(db: AsyncSession, state: SessionState) -> dict[str, str]:
    """Scene id -> image URL of this session's own scene copies, for its time of day."""
    picker = await load_scene_image_picker(db, state)
    res = await db.execute(
        select(WorldScene.id, WorldScene.image_url, WorldScene.image_variants).where(
            WorldScene.session_id == state.session_id
        )
    )
    images = {row.id: picker.url(row.id, row.image_url, row.image_variants) for row in res.all()}
    return {scene_id: url for scene_id, url in images.items() if url}


async def build_session_map(db: AsyncSession, state: SessionState) -> dict[str, Any] | None:
    """The session's own map, augmented with adjacent unvisited scenes."""
    world_map = await AdventureLogic.get_or_create_map(
        db, state.template_id, session_id=state.session_id
    )
    if not world_map:
        return None
    map_dict = MapEngine.to_dict(world_map)
    map_dict["current_scene_id"] = MapEngine._safe_id(state.current_scene_id)
    # A node keeps the image it had when the scene was first visited, so prefer the session
    # scene's current image (e.g. regenerated since); heal the rest.
    scene_images = await _session_scene_images(db, state)
    for node in map_dict.get("nodes", {}).values():
        if not isinstance(node, dict):
            continue
        image_url = scene_images.get(str(node.get("id") or "")) or node.get("image_url")
        if image_url:
            node["image_url"] = AdventureLogic.resolve_existing_data_asset_url(image_url)

    exits = await load_map_exits(db, state.template_id, state.session_id)
    map_dict = MapEngine.augment_map_data(
        map_dict, exits, state.current_scene_id, state.exit_states
    )
    await mark_closed_edges(db, state, exits, map_dict)
    from backend.engine.interaction.session_map_sections import attach_map_sections

    return await attach_map_sections(
        db, map_dict, state.template_id, session_id=state.session_id, state=state
    )


async def load_full_world_debug(db: AsyncSession, state: SessionState, requested: bool) -> Any:
    if not requested or not (settings.TALEWEAVER_DEBUG_ENABLED or state.is_debug_enabled):
        return None
    try:
        from backend.api.routes.adventures.editor import _build_adventure_editor_assets

        return await _build_adventure_editor_assets(state.template_id, db)
    except Exception as exc:
        logger.warning("Could not build full_world debug payload: %s", exc)
        return None


async def resolve_prompt_suggestions(
    db: AsyncSession, state: SessionState, current_user: User
) -> list[str]:
    """Stored suggestions, or player-only fallback suggestions built on session load."""
    prompt_suggestions = GameTurnManager.extract_prompt_suggestions(state.exit_states or {})
    if prompt_suggestions:
        return prompt_suggestions
    try:
        manager = GameTurnManager(db, state.session_id, current_user)
        if not await manager.initialize():
            return prompt_suggestions
        ctx = await manager.suggestions.build_player_only_suggestion_context()
        prompt_suggestions = manager.suggestions.fallback_prompt_suggestions(
            scene_label=ctx.get("scene_label", ""),
            visible_objects=ctx.get("visible_objects", []),
            visible_npcs=ctx.get("visible_npcs", []),
            inventory_items=ctx.get("inventory_items", []),
        )
        manager.suggestions.set_prompt_suggestions_state(prompt_suggestions)
        await db.commit()
    except Exception as exc:
        logger.warning("Could not build fallback prompt suggestions on session load: %s", exc)
    return prompt_suggestions


async def _run_transition_hooks(
    manager: GameTurnManager, open_seq_id: str | None, active_before: str | None
) -> None:
    """End hooks of the chapter completed on load and start hooks of the one that follows it."""
    active_now = manager.state.active_sequence_id
    if not await manager.initialize():
        return
    try:
        await run_sequence_transition_hooks(
            manager,
            manager._save_chat_message,
            manager.adventure,
            completed_since(manager.state, open_seq_id),
            active_now if active_now != active_before else None,
        )
    except GameOverError as goe:
        await end_or_respawn(manager, goe)


async def apply_pending_sequence_progress(
    db: AsyncSession,
    state: SessionState,
    adventure: AdventureTemplate | None,
    avatar: Avatar | None,
    user: User,
) -> bool:
    """Evaluates sequence progress on load; returns True when new system messages were saved.

    The endpoints for switches and locks change the state without a turn, so a chapter they
    finish is completed here, together with its transition hooks.
    Completing the final sequence here also ends the adventure, like it does during a turn,
    unless the adventure has its own win guard.
    """
    if not (adventure and avatar):
        return False
    active_before = state.active_sequence_id
    open_seq_id = open_sequence_id(state)
    seq_messages = AdventureLogic.evaluate_sequence_progress(
        adventure=adventure,
        state=state,
        avatar=avatar,
        # Start hooks need a turn: a chapter whose activation scene was entered waits for it.
        activate_scenes=False,
    )
    if not seq_messages:
        return False
    for seq_msg in seq_messages:
        db.add(ChatMessage(session_id=state.session_id, role="system", content=seq_msg))
    manager = GameTurnManager(
        db, state.session_id, user, state=state, adventure=adventure, avatar=avatar
    )
    await _run_transition_hooks(manager, open_seq_id, active_before)
    session_status = state.session.status if state.session else None
    from backend.engine.sessions.campaign_continuation import (
        campaign_continues,
        take_to_be_continued_note,
    )
    from backend.engine.turn.out_of_turn_progress import last_sequence_ends_adventure

    all_completed = last_sequence_ends_adventure(adventure, state)
    if all_completed and state.is_completed is not True and await campaign_continues(db, state):
        note = take_to_be_continued_note(state)
        if note:
            db.add(ChatMessage(session_id=state.session_id, role="system", content=note))
        all_completed = False
    if (state.is_completed is True or all_completed) and session_status not in TERMINAL_STATUSES:
        await manager._finalize_session("completed", "Victory achieved!")
    await db.commit()
    return True


def build_awards_for_snapshot(
    state: SessionState, adventure: AdventureTemplate | None, current_user: User
) -> list[dict[str, Any]]:
    if adventure:
        adventure_awards = adventure.awards
    else:
        manifest_adventure = AdventureLogic.extract_manifest_snapshot(state).get("adventure") or {}
        adventure_awards = manifest_adventure.get("awards")
    return AdventureLogic.build_awards_payload(
        user_earned_awards=current_user.earned_awards,
        adventure_awards=adventure_awards or [],
        adventure_id=adventure.id if adventure else state.template_id,
        session_id=state.session_id,
    )
