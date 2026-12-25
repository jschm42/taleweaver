"""Editor endpoints for a scene's dawn, dusk and night images (``WorldScene.image_variants``).

- ``POST   .../editor/scenes/{scene_id}/image-variants/{phase}``: draws the image from the
  scene's own prompt plus the time of day (one image, scene model quality of the settings).
- ``POST   .../image-variants/{phase}/upload`` (form: ``file``): an own image.
- ``DELETE .../image-variants/{phase}``: back to the day image; the file stays in the library.

Every answer carries the scene's ``image_variants``. Spec: docs/specs/scene_image_variants.md.
"""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.assets import (
    _build_visual_prompt,
    _store_uploaded_visual,
    _validate_upload_content,
    checked_visual,
)
from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.core import prompts
from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.style_catalog import resolve_style_instruction, resolve_tone_instruction
from backend.engine.media.image_prompt_context import scene_context
from backend.engine.media.media_engine import MediaEngine
from backend.engine.rules.scene_image_variants import normalize_variants
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldScene

router = APIRouter(tags=["Editor"])
_BASE = "/{template_id}/editor/scenes/{scene_id}/image-variants/{phase}"
VariantPhase = Literal["dawn", "dusk", "night"]


class VariantRequest(BaseModel):
    # Replaces the scene's default prompt; the time of day is always added.
    prompt: str = Field(default="", max_length=4000)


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


async def _store(db: AsyncSession, scene: WorldScene, phase: str, url: str | None) -> dict:
    """Sets or (``None``) removes one variant and commits."""
    # Drawing takes a while: read the row again so a variant stored meanwhile is not lost.
    await db.refresh(scene, ["image_variants"])
    variants = {**(normalize_variants(scene.image_variants) or {}), phase: url}
    scene.image_variants = normalize_variants(variants)
    await db.commit()
    return {"scene_id": scene.id, "image_variants": scene.image_variants or {}}


def _variant_prompt(
    adv: AdventureTemplate, user: User, scene: WorldScene, phase: str, custom: str, style: str
) -> str:
    base = _build_visual_prompt(
        "scene",
        scene,
        custom,
        style_instruction=style,
        tone_instruction=resolve_tone_instruction(adv.selected_tone, user.tone_catalog),
        context=scene_context(scene.decorative_objects),
    )
    return f"{base} {prompts.SCENE_IMAGE_PHASE_PROMPTS[phase]}"


@router.post(_BASE)
async def generate_scene_variant(
    template_id: str,
    scene_id: str,
    phase: VariantPhase,
    payload: VariantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Draws the scene for another time of the day and stores the image."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    scene = await _template_scene_or_404(db, template_id, scene_id)
    style = resolve_style_instruction(adv.selected_image_styles, current_user.image_styles_catalog)
    t2i = current_user.t2i_settings or {}
    url = await checked_visual(
        asyncio.wait_for(
            MediaEngine.generate_scene_image(
                prompt=_variant_prompt(adv, current_user, scene, phase, payload.prompt, style),
                adventure_id=adv.id,
                user_config={"t2i_settings": t2i, "adventure_title": adv.title},
                api_keys=current_user.encrypted_api_keys,
                style_instruction=style,
                use_advanced_model=t2i.get("scene_model_quality", "advanced") == "advanced",
            ),
            timeout=float(settings.VISUAL_TIMEOUT),
        )
    )
    return await _store(db, scene, phase, url)


@router.post(f"{_BASE}/upload")
async def upload_scene_variant(
    template_id: str,
    scene_id: str,
    phase: VariantPhase,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """An own image (PNG, JPEG or WEBP; checked like every scene image)."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    scene = await _template_scene_or_404(db, template_id, scene_id)
    content = await file.read()
    _validate_upload_content(content, file.content_type, "scene")
    url = _store_uploaded_visual(adv.id, "scene", file.content_type, f"{scene.id}_{phase}", content)
    return await _store(db, scene, phase, url)


@router.delete(_BASE)
async def delete_scene_variant(
    template_id: str,
    scene_id: str,
    phase: VariantPhase,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    scene = await _template_scene_or_404(db, template_id, scene_id)
    return await _store(db, scene, phase, None)
