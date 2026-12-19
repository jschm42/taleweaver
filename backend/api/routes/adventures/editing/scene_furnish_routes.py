"""Editor endpoint that suggests a scene's furnishing with the small model.

``POST /{template_id}/editor/scenes/{scene_id}/furnish`` returns decorations and, on request, up
to three usable objects. Nothing is stored: the editor shows the suggestions and saves what the
author keeps. Prompt and clean-up: ``engine/world/scene_furnishing.py``.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.adventures.templates import _small_model_choice
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.llm_router import GameMasterLLM
from backend.engine.world.scene_furnishing import (
    SceneFurnishing,
    build_furnish_prompt,
    build_furnish_system_prompt,
    clean_furnishing,
    free_decorations,
)
from backend.engine.world.sections import normalize_sections
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Editor"])


class FurnishRequest(BaseModel):
    include_objects: bool = False


async def _template_scene_or_404(db: AsyncSession, template_id: str, scene_id: str) -> WorldScene:
    result = await db.execute(
        select(WorldScene).where(
            WorldScene.template_id == template_id,
            WorldScene.session_id.is_(None),
            WorldScene.id == scene_id,
        )
    )
    scene = result.scalars().first()
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return scene


async def _object_names(db: AsyncSession, template_id: str, scene_id: str) -> list[str]:
    rows = await db.execute(
        select(WorldEntity.name).where(
            WorldEntity.template_id == template_id,
            WorldEntity.session_id.is_(None),
            WorldEntity.entity_type == "OBJECT",
            WorldEntity.current_scene_id == scene_id,
        )
    )
    return [name for name in rows.scalars().all() if name]


@router.post("/{template_id}/editor/scenes/{scene_id}/furnish", response_model=SceneFurnishing)
async def furnish_scene(
    template_id: str,
    scene_id: str,
    payload: FurnishRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SceneFurnishing:
    """Suggests decorations and optional usable objects for one scene (nothing is stored)."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    scene = await _template_scene_or_404(db, template_id, scene_id)
    if not payload.include_objects and not free_decorations(scene):
        return SceneFurnishing(decorations=[], objects=[])

    names = await _object_names(db, template_id, scene_id)
    sections = normalize_sections(adv.world_sections)
    section = next((s for s in sections if s["id"] == scene.section_id), None)
    provider, model = _small_model_choice(current_user)
    llm = GameMasterLLM(user=current_user, provider=provider, model_category="small")
    try:
        raw = await llm.aexecute_complex_task(
            system_prompt=build_furnish_system_prompt(adv),
            user_prompt=build_furnish_prompt(
                adv, scene, section, names, include_objects=payload.include_objects
            ),
            response_model=SceneFurnishing,
            model=model,
        )
    except Exception as exc:
        logger.error("Furnishing scene %s of %s failed: %s", scene.id, template_id, exc)
        raise HTTPException(status_code=500, detail="Failed to furnish the scene.") from exc
    return clean_furnishing(raw, scene, names, include_objects=payload.include_objects)
