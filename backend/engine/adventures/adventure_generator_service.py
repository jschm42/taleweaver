import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.adventure_identity import new_origin_id
from backend.core.content_credits import resolve_content_credits
from backend.core.generation_error_log import (
    append_generation_log_entry,
    format_creation_error,
    record_generation_error,
)
from backend.core.style_catalog import default_image_styles_catalog
from backend.engine.adventures.license_defaults import default_license_fields
from backend.engine.rules.rule_engine import AdventureGenerationRequest
from backend.engine.world.sections import default_section
from backend.engine.world.world_generator import WorldGenerator, is_image_moderation_error
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

logger = logging.getLogger(__name__)


def _clean_tone(val: Any) -> Optional[str]:
    if not val:
        return None
    if isinstance(val, dict):
        return val.get("id") or val.get("name") or str(val)
    return str(val)


def _create_initial_template(
    new_id: str,
    user: User,
    request: AdventureGenerationRequest,
    images_enabled: bool,
) -> AdventureTemplate:
    return AdventureTemplate(
        id=new_id,
        owner_id=user.id,
        origin_id=new_origin_id(),
        title=request.title,
        original_prompt=request.prompt,
        world_sections=[default_section(request.title)],
        min_scenes=request.min_scenes,
        max_scenes=request.max_scenes,
        min_items=getattr(request, "min_items", None),
        max_items=getattr(request, "max_items", None),
        container_generation_enabled=getattr(request, "container_generation_enabled", True),
        scripts_generation_enabled=getattr(request, "scripts_generation_enabled", False),
        min_containers=getattr(request, "min_containers", None),
        max_containers=getattr(request, "max_containers", None),
        text_log_generation_enabled=getattr(request, "text_log_generation_enabled", True),
        min_text_logs=getattr(request, "min_text_logs", None),
        max_text_logs=getattr(request, "max_text_logs", None),
        generate_scene_images=images_enabled,
        selected_image_styles=request.selected_image_styles,
        selected_tone=_clean_tone(request.selected_tone),
        min_awards=request.min_awards,
        max_awards=request.max_awards,
        award_generation_enabled=request.award_generation_enabled,
        quest_generation_enabled=getattr(request, "quest_generation_enabled", True),
        min_quests=getattr(request, "min_quests", None),
        max_quests=getattr(request, "max_quests", None),
        sequences=getattr(request, "sequences", None),
        generation_strictness=getattr(request, "generation_strictness", "creative"),
        creation_status="Initializing...",
        is_ready=False,
        **default_license_fields(
            user.username, credits=resolve_content_credits(user.game_settings)
        ),
    )


class AdventureGeneratorService:
    @staticmethod
    async def get_available_image_styles(user: User) -> list[str]:
        """Returns the list of available image styles for the user."""
        catalog = user.image_styles_catalog or []
        if not catalog:
            catalog = default_image_styles_catalog()
        # Return names/IDs of styles
        return [s.get("id") or s.get("name") for s in catalog if s.get("id") or s.get("name")]

    @staticmethod
    async def get_available_tones(user: User) -> list[str]:
        """Returns the list of available narrative tones."""
        catalog = user.tone_catalog or []
        if not catalog:
            return [
                "Heroic",
                "Grimdark",
                "Whimsical",
                "Horror",
                "Satirical",
                "Mystery",
                "Serious",
                "Cyberpunk",
                "Post-Apocalyptic",
            ]
        return [t.get("id") or t.get("name") for t in catalog if t.get("id") or t.get("name")]

    @staticmethod
    async def generate_adventure(
        db: AsyncSession,
        user: User,
        request: AdventureGenerationRequest,
        progress_callback: Callable[[str], Optional[Awaitable[None]]] = None,
    ) -> str:
        """
        Triggers the world generation and saves the new template to the user's library.
        Returns the ID of the new adventure.
        """
        images_enabled = bool(request.generate_scene_images)
        new_id = str(uuid.uuid4())
        new_template = _create_initial_template(new_id, user, request, images_enabled)
        db.add(new_template)
        await db.flush()

        if progress_callback:
            await progress_callback("Initializing adventure generation...")

        logger.info(f"Starting background generation for adventure '{request.title}' ({new_id})")

        try:
            # Note: We await here because the GameTurnManager expects a resolution
            # to narrate back to the player. In a production environment, this might
            # be a Celery task or similar, but for TaleWeaver's current architecture,
            # awaiting is consistent with how manual generation works.
            await WorldGenerator.generate_world(
                db=db,
                user=user,
                template_id=new_id,
                title=request.title,
                original_prompt=request.prompt,
                sequences=getattr(request, "sequences", None),
                generation_strictness=getattr(request, "generation_strictness", "creative"),
                generate_scene_images=images_enabled,
                generate_npc_images=images_enabled,
                generate_item_images=images_enabled,
                min_scenes=request.min_scenes,
                max_scenes=request.max_scenes,
                min_items=getattr(request, "min_items", None),
                max_items=getattr(request, "max_items", None),
                container_generation_enabled=getattr(request, "container_generation_enabled", True),
                scripts_generation_enabled=getattr(request, "scripts_generation_enabled", False),
                min_containers=getattr(request, "min_containers", None),
                max_containers=getattr(request, "max_containers", None),
                text_log_generation_enabled=getattr(request, "text_log_generation_enabled", True),
                min_text_logs=getattr(request, "min_text_logs", None),
                max_text_logs=getattr(request, "max_text_logs", None),
                award_generation_enabled=request.award_generation_enabled,
                min_awards=request.min_awards,
                max_awards=request.max_awards,
                quest_generation_enabled=getattr(request, "quest_generation_enabled", True),
                min_quests=getattr(request, "min_quests", None),
                max_quests=getattr(request, "max_quests", None),
                min_sequences=getattr(request, "min_sequences", None),
                max_sequences=getattr(request, "max_sequences", None),
                selected_image_styles=request.selected_image_styles,
                selected_tone=new_template.selected_tone,
                status_callback=progress_callback,
            )

            # Re-fetch or refresh to ensure we have the latest state before final update
            await db.refresh(new_template)
            new_template.is_ready = True
            new_template.creation_status = "Ready"
            await db.flush()

            if progress_callback:
                await progress_callback("Adventure generation complete. Finalizing...")

            logger.info(f"Adventure generation successful: {new_id}")
            return new_id

        except Exception as e:
            logger.exception(f"Adventure generation failed for {new_id}: {e}")

            if is_image_moderation_error(e):
                await db.refresh(new_template)
                new_template.is_ready = True
                new_template.creation_status = "Ready"
                new_template.creation_error = (
                    "Notice: One or more images were blocked by safety filters and replaced with placeholders. "
                    "You can regenerate them later in the editor."
                )
                await db.flush()
                if progress_callback:
                    await progress_callback("Adventure generation complete with image warnings.")
                return new_id

            error_entry = record_generation_error(
                e, stage="world_generation", template_id=new_id, user_id=user.id
            )
            if progress_callback:
                await progress_callback(f"Adventure generation failed: {e}")
            # Ensure we update the template status so the user doesn't see it hanging
            try:
                await db.refresh(new_template)
                new_template.creation_status = "Failed"
                new_template.creation_error = format_creation_error(error_entry)
                append_generation_log_entry(new_template, error_entry)
                await db.flush()
            except Exception as update_err:
                logger.warning(
                    "Could not persist failure status for adventure %s: %s", new_id, update_err
                )
            raise e
