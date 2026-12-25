"""Builds the first game session of a freshly generated adventure from its template.

The session plays the adventure's preselected character (the Ghost when it has none) and gets
its own copy of the world (scenes, exits, entities) and visuals, so later template edits never
leak into running sessions.
"""

import logging
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.session_items import (
    backfill_avatar_items_from_template_entities,
)
from backend.engine.characters.hero_kit import kit_overrides, roster_item_ids
from backend.engine.characters.presets import find_preset
from backend.engine.characters.roster import ghost_sheet, load_roster, sheet_to_session_avatar
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.session_assets import copy_data_asset_to_session
from backend.engine.sessions.session_cloning import clone_entity
from backend.engine.world.scene_fields import scene_content
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

logger = logging.getLogger(__name__)

_EXIT_COPY_FIELDS = (
    "from_scene_id",
    "to_scene_id",
    "label",
    "exit_type",
    "is_locked",
    "is_revealed",
    "companions_allowed",
    "travel_minutes",
    "travel_label",
    "access",
    "lock_description",
    "code_to_unlock",
    "item_to_unlock",
    "rule_to_unlock",
    "dynamic_zone",
)


async def _first(db: AsyncSession, statement: Any) -> Any:
    return (await db.execute(statement)).scalars().first()


async def _template_rows(db: AsyncSession, model: Any, template_id: str) -> list[Any]:
    result = await db.execute(
        select(model).where(model.template_id == template_id, model.session_id.is_(None))
    )
    return list(result.scalars().all())


async def _session_avatar_from_roster(
    db: AsyncSession,
    template: AdventureTemplate,
    user_id: str,
    session_id: str,
    asset_cache: dict[str, str],
) -> tuple[Avatar, dict[str, dict[str, Any]]]:
    """The session avatar of the preselected character (the Ghost without any) and the entity
    overrides that hand it its starting items."""
    characters, selection = await load_roster(db, template)
    sheet = find_preset(characters, selection["default_hero_id"]) or ghost_sheet()
    session_avatar = sheet_to_session_avatar(sheet, user_id, template.id)
    session_avatar.profile_image = AdventureLogic.heal_template_avatar_profile_image(
        template.id, session_avatar.profile_image
    )
    template_objects = [
        e
        for e in await _template_rows(db, WorldEntity, template.id)
        if e.entity_type == "OBJECT" and e.id
    ]
    chosen = {str(i) for i in session_avatar.inventory}
    chosen |= {str(i) for i in session_avatar.equipment.values() if i}
    overrides = kit_overrides(chosen, roster_item_ids(characters, selection), template_objects)
    if template_objects:
        backfill_avatar_items_from_template_entities(
            session_avatar, {e.id: e for e in template_objects}
        )
    db.add(session_avatar)
    await db.flush()
    copied_protagonist = copy_data_asset_to_session(
        session_id, "protagonist", session_avatar.profile_image, asset_cache
    )
    if copied_protagonist:
        session_avatar.profile_image = copied_protagonist
    return session_avatar, overrides


async def _copy_world_to_session(
    db: AsyncSession,
    template_id: str,
    session_id: str,
    asset_cache: dict[str, str],
    item_overrides: dict[str, dict[str, Any]],
) -> None:
    """Copy template scenes, exits and entities into the session (skipped if already present)."""
    existing = await db.execute(
        select(WorldScene.id).where(WorldScene.session_id == session_id).limit(1)
    )
    if existing.scalar_one_or_none() is not None:
        return

    for scene in await _template_rows(db, WorldScene, template_id):
        image = copy_data_asset_to_session(session_id, "scenes", scene.image_url, asset_cache)
        db.add(
            WorldScene(
                **scene_content(scene),
                session_id=session_id,
                template_id=None,
                image_url=image or scene.image_url,
            )
        )

    for exit_row in await _template_rows(db, WorldExit, template_id):
        db.add(
            WorldExit(
                session_id=session_id,
                template_id=None,
                **{field: getattr(exit_row, field) for field in _EXIT_COPY_FIELDS},
            )
        )

    for entity in await _template_rows(db, WorldEntity, template_id):
        image = copy_data_asset_to_session(session_id, "entities", entity.image_url, asset_cache)
        db.add(
            clone_entity(
                entity,
                session_id,
                image,
                **{
                    "is_in_inventory": entity.is_in_inventory,
                    "unlock_rule": entity.unlock_rule,
                    **item_overrides.get(entity.id, {}),
                },
            )
        )


async def _store_asset_snapshot(
    db: AsyncSession,
    template_id: str,
    session_id: str,
    session_state: SessionState,
    cover_url: Optional[str],
    protagonist_image: Optional[str],
    has_avatar: bool,
    asset_cache: dict[str, str],
) -> None:
    entity_images: dict[str, Optional[str]] = {}
    for ent in await _template_rows(db, WorldEntity, template_id):
        if not ent.id:
            continue
        copied = copy_data_asset_to_session(session_id, "entities", ent.image_url, asset_cache)
        entity_images[ent.id] = copied or ent.image_url

    entity_states = deepcopy(session_state.entity_states or {})
    raw_snapshot = entity_states.get("__asset_snapshot__")
    snapshot = dict(raw_snapshot) if isinstance(raw_snapshot, dict) else {}
    snapshot["cover"] = cover_url
    snapshot["protagonist"] = protagonist_image if has_avatar else snapshot.get("protagonist")
    snapshot["entity_images"] = entity_images
    entity_states["__asset_snapshot__"] = snapshot
    session_state.entity_states = entity_states


async def materialize_initial_session_from_template(
    db: AsyncSession,
    template_id: str,
    session_id: str,
) -> None:
    """Ensure the initial session is a complete session-owned copy of template world + visuals."""
    game_session = await _first(db, select(GameSession).where(GameSession.id == session_id))
    if not game_session:
        return

    session_state = await _first(
        db, select(SessionState).where(SessionState.session_id == session_id)
    )
    template = await _first(
        db, select(AdventureTemplate).where(AdventureTemplate.id == template_id)
    )

    asset_cache: dict[str, str] = {}
    copied_cover = copy_data_asset_to_session(
        session_id, "cover", template.image_url if template else None, asset_cache
    )
    if copied_cover:
        game_session.adventure_image_url = copied_cover

    protagonist_image = None
    item_overrides: dict[str, dict[str, Any]] = {}
    if template:
        session_avatar, item_overrides = await _session_avatar_from_roster(
            db, template, game_session.user_id, session_id, asset_cache
        )
        game_session.avatar_id = session_avatar.id
        if session_state:
            session_state.avatar_id = session_avatar.id
        protagonist_image = session_avatar.profile_image

    await _copy_world_to_session(db, template_id, session_id, asset_cache, item_overrides)

    if session_state:
        await _store_asset_snapshot(
            db,
            template_id,
            session_id,
            session_state,
            game_session.adventure_image_url,
            protagonist_image,
            template is not None,
            asset_cache,
        )
