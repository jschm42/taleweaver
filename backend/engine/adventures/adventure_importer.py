import io
import json
import logging
import os
import zipfile
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.adventure_format import validate_manifest_version
from backend.core.adventure_identity import manifest_origin_id
from backend.core.banner_text import manifest_banner_text
from backend.core.config import settings
from backend.core.content_rating import (
    AgeRatingPolicyError,
    enforce_manifest_age_rating,
    manifest_age_rating,
    manifest_content_warnings,
)
from backend.core.content_rules import manifest_content_guidelines
from backend.core.manifest_extensions import EXTENSIONS_KEY, manifest_extensions
from backend.core.narrator_voices import normalize_voice
from backend.core.ui_theme import normalize_ui_theme
from backend.engine.adventures import premise
from backend.engine.adventures.adventure_import_support import (
    check_adz_limits,
    collect_existing_image_urls,
    extract_adz_assets,
    fill_start_scene_ids,
    find_existing_template,
    load_owner,
    read_adz_manifest,
    resolve_import_user,
    resolve_scene_variants,
)
from backend.engine.adventures.adventure_import_support import (
    ensure_within_data_dir as _ensure_within_data_dir,
)
from backend.engine.audio.audio_assets import map_imported_audio
from backend.engine.audio.audio_library import normalize_tracks, title_track_or_none
from backend.engine.characters.transfer import import_hero_section
from backend.engine.conversations.settings import normalize_conversation_settings
from backend.engine.cutscenes.library import cutscene_ref_or_none
from backend.engine.cutscenes.transfer import imported_cutscenes
from backend.engine.features.settings import normalize_features
from backend.engine.manifest_apply.adventure_meta import adventure_field
from backend.engine.media.image_prompt_context import clean_appearance
from backend.engine.rules.item_logic import normalize_equipment_keys
from backend.engine.rules.sequence_walkthrough import apply_legacy_walkthrough
from backend.engine.rules.status_effects import normalize_status_effects
from backend.engine.world.sections import manifest_sections
from backend.engine.world.world_generator import WorldGenerator
from backend.engine.world.world_map_layout import imported_map_layout
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.utils.text_utils import generate_adventure_id, generate_session_id

logger = logging.getLogger(__name__)


# Canonical URLs for well-known license identifiers. Used to auto-fill the
# license_url field during import when a manifest only specifies a short
# license name like "CC BY-NC 4.0" or "MIT".
_LICENSE_URL_DEFAULTS: dict[str, str] = {
    "cc by-nc 4.0": "https://creativecommons.org/licenses/by-nc/4.0/",
    "cc by 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "cc by-sa 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "cc by-nc-sa 4.0": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    "cc by-nd 4.0": "https://creativecommons.org/licenses/by-nd/4.0/",
    "cc by-nc-nd 4.0": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
    "cc0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "mit": "https://opensource.org/licenses/MIT",
    "apache-2.0": "https://www.apache.org/licenses/LICENSE-2.0",
    "apache 2.0": "https://www.apache.org/licenses/LICENSE-2.0",
    "gpl-3.0": "https://www.gnu.org/licenses/gpl-3.0.html",
    "gpl-3.0-or-later": "https://www.gnu.org/licenses/gpl-3.0.html",
    "lgpl-3.0": "https://www.gnu.org/licenses/lgpl-3.0.html",
    "bsd-3-clause": "https://opensource.org/licenses/BSD-3-Clause",
    "bsd-2-clause": "https://opensource.org/licenses/BSD-2-Clause",
    "isc": "https://opensource.org/licenses/ISC",
    "unlicense": "https://unlicense.org/",
    "proprietary": "",
}


def _resolve_license_url(explicit_url: Optional[str], license_name: Optional[str]) -> Optional[str]:
    """Return the license URL, falling back to a known canonical URL for the
    license name if no explicit URL is provided. Returns None when neither is
    available or the license is unknown."""
    if explicit_url:
        return explicit_url
    if not license_name:
        return None
    return _LICENSE_URL_DEFAULTS.get(license_name.strip().lower())


def _gm_time_control(*sources: Optional[dict[str, Any]]) -> bool:
    """The first explicit ``gm_time_control`` of the sources; older files default to True."""
    for source in sources:
        value = (source or {}).get("gm_time_control")
        if value is not None:
            return bool(value)
    return True


def _apply_imported_media(
    template: Any, manifest_data: dict, adv_data: dict, asset_mapping: dict
) -> None:
    """Audio library, title track, world map image and cut-scenes of an imported ``.adz``."""
    map_imported_audio(manifest_data, asset_mapping)
    template.audio_tracks = normalize_tracks(
        adv_data.get("audio_tracks") or adv_data.get("music_tracks"), template.id
    )
    template.audio_enabled = bool(
        adv_data.get("audio_enabled", adv_data.get("music_enabled", True))
    )
    template.title_track_id = title_track_or_none(
        adv_data.get("title_track_id"), template.audio_tracks
    )
    template.world_map_layout = imported_map_layout(adv_data.get("world_map_layout"), asset_mapping)
    template.cutscenes = imported_cutscenes(adv_data.get("cutscenes"), asset_mapping)
    template.intro_cutscene_id = cutscene_ref_or_none(
        adv_data.get("intro_cutscene_id"), template.cutscenes
    )
    template.win_cutscene_id = cutscene_ref_or_none(
        adv_data.get("win_cutscene_id"), template.cutscenes
    )
    template.game_over_cutscene_id = cutscene_ref_or_none(
        adv_data.get("game_over_cutscene_id"), template.cutscenes
    )


def _imported_characters(
    manifest_data: dict, adv_data: dict, asset_mapping: dict
) -> dict[str, Any]:
    """The file's characters for ``apply_manifest``: the roster keys (portraits mapped) and,
    for an older file, its ``protagonist`` block (its portrait maps via ``PROTAGONIST``)."""
    section: dict[str, Any] = import_hero_section(adv_data, asset_mapping)
    prot = manifest_data.get("protagonist")
    if isinstance(prot, dict) and prot:
        legacy = dict(prot)
        legacy.setdefault("starting_inventory", prot.get("inventory", []))
        legacy.setdefault("starting_equipment", prot.get("equipment", {}))
        section["protagonist"] = legacy
    return section


class AdventureConflictError(Exception):
    """Raised when an adventure being imported already exists."""

    def __init__(
        self,
        title: str,
        existing_version: Optional[str],
        new_version: Optional[str],
        template_id: str,
    ):
        self.title = title
        self.existing_version = existing_version
        self.new_version = new_version
        self.template_id = template_id
        super().__init__(f"Adventure '{title}' already exists.")


class AdventureTemplateImporter:
    @staticmethod
    async def import_from_directory(
        db: AsyncSession,
        directory: str,
        owner_id: Optional[str] = None,
        delete_after: bool = False,
        allow_session: bool = False,
        overwrite: bool = False,
    ):
        """Scans a directory for .adv or .adz files and imports them."""
        if not os.path.exists(directory):
            logger.warning(f"Import directory {directory} does not exist.")
            return

        files = [f for f in os.listdir(directory) if f.endswith(".adv") or f.endswith(".adz")]
        if not files:
            return

        logger.info(f"Found {len(files)} potential adventures to import in {directory}")

        for filename in files:
            file_path = os.path.abspath(os.path.join(directory, filename))
            try:
                success = await AdventureTemplateImporter.import_file(
                    db,
                    file_path,
                    owner_id=owner_id,
                    allow_session=allow_session,
                    overwrite=overwrite,
                )
                if success and delete_after:
                    os.remove(file_path)
                    logger.info(f"Successfully imported and deleted {filename}")
                elif success:
                    logger.info(f"Successfully imported {filename}")
            except AdventureConflictError as e:
                logger.warning(f"Skipping '{filename}': already exists (title='{e.title}')")
            except Exception as e:
                logger.error(f"Error during import of {file_path}: {e}")

    @staticmethod
    async def delete_template_for_overwrite(db: AsyncSession, template_id: str):
        """Helper to cleanly delete a template, decoupling sessions and cleaning assets before overwrite import."""
        from backend.engine.sessions.adventure_logic import AdventureLogic

        await AdventureLogic.delete_adventure(db, template_id)

    @staticmethod
    async def _resolve_existing_template(
        db: AsyncSession,
        owner_id: Optional[str],
        title: str,
        origin_id: Optional[str],
        new_version: Optional[str],
        overwrite: bool,
    ) -> None:
        """Raise AdventureConflictError for an existing template, or delete it when overwriting."""
        existing = await find_existing_template(db, owner_id, title, origin_id)
        if not existing:
            return
        if not overwrite:
            raise AdventureConflictError(
                title=title,
                existing_version=existing.version,
                new_version=new_version,
                template_id=existing.id,
            )
        logger.info(f"Overwriting existing adventure '{title}'...")
        await AdventureTemplateImporter.delete_template_for_overwrite(db, existing.id)

    @staticmethod
    async def import_file(
        db: AsyncSession,
        file_path: str,
        owner_id: Optional[str] = None,
        allow_session: bool = True,
        overwrite: bool = False,
    ) -> bool:
        """Imports a single file (.adv or .adz)."""
        if file_path.endswith(".adz"):
            with open(file_path, "rb") as f:
                return await AdventureTemplateImporter.import_adz(
                    db, f.read(), owner_id=owner_id, overwrite=overwrite
                )
        elif file_path.endswith(".adv"):
            with open(file_path, encoding="utf-8") as f:
                payload = json.load(f)
                return await AdventureTemplateImporter.import_adv_manifest(
                    db, payload, owner_id=owner_id, allow_session=allow_session, overwrite=overwrite
                )
        return False

    @staticmethod
    async def import_adz(
        db: AsyncSession, adz_data: bytes, owner_id: Optional[str] = None, overwrite: bool = False
    ) -> bool:
        """Logic for ADZ (ZIP) import, including assets."""
        try:
            zip_buffer = io.BytesIO(adz_data)

            with zipfile.ZipFile(zip_buffer, "r") as zip_file:
                # Zip-bomb / resource-exhaustion guards.
                if not check_adz_limits(zip_file.infolist()):
                    return False

                manifest_data = read_adz_manifest(zip_file)
                if manifest_data is None:
                    return False
                await enforce_manifest_age_rating(db, manifest_data)
                adv_data = manifest_data["adventure"]

                # Check if template with this title or origin_id already exists for this owner
                origin_id = manifest_origin_id(manifest_data)
                await AdventureTemplateImporter._resolve_existing_template(
                    db, owner_id, adv_data["title"], origin_id, adv_data.get("version"), overwrite
                )

                # Create new template ID
                new_template_id = generate_adventure_id(adv_data["title"])

                enforcement_mode = adv_data.get("rule_enforcement_mode", "rpg")
                is_strict = (
                    adv_data.get("strict_rules")
                    if "strict_rules" in adv_data
                    else (enforcement_mode != "chat")
                )

                # Create AdventureTemplate record
                resolved_license = adv_data.get("license") or manifest_data.get("license")
                resolved_license_url = _resolve_license_url(
                    adv_data.get("license_url") or manifest_data.get("license_url"),
                    resolved_license,
                )
                new_template = AdventureTemplate(
                    id=new_template_id,
                    owner_id=owner_id,
                    title=adv_data["title"],
                    version=adv_data.get("version"),
                    sequences=adv_data.get("sequences") or manifest_data.get("sequences"),
                    creator=adv_data.get("creator") or manifest_data.get("creator"),
                    copyright=adv_data.get("copyright") or manifest_data.get("copyright"),
                    license=resolved_license,
                    license_url=resolved_license_url,
                    trailer_url=adv_data.get("trailer_url") or manifest_data.get("trailer_url"),
                    banner_text=manifest_banner_text(manifest_data),
                    age_rating=manifest_age_rating(manifest_data),
                    content_warnings=manifest_content_warnings(manifest_data),
                    content_guidelines=manifest_content_guidelines(manifest_data),
                    original_prompt=adv_data.get("original_prompt") or adv_data.get("context"),
                    premise=premise.manifest_premise(adv_data, manifest_data) or None,
                    strict_rules=is_strict,
                    rule_enforcement_mode=enforcement_mode,
                    time_per_turn=adv_data.get("time_per_turn", 5),
                    pacing_minutes=adv_data.get("pacing_minutes", 5),
                    max_time_per_turn=adv_data.get("max_time_per_turn")
                    or manifest_data.get("max_time_per_turn"),
                    gm_time_control=_gm_time_control(adv_data, manifest_data),
                    max_memory_turns=adv_data.get("max_memory_turns")
                    or manifest_data.get("max_memory_turns")
                    or 10,
                    clock_enabled=adv_data.get("clock_enabled", False),
                    ui_theme=normalize_ui_theme(
                        adv_data.get("ui_theme") or manifest_data.get("ui_theme")
                    ),
                    generate_scene_images=adv_data.get("generate_scene_images", False),
                    generate_npc_images=adv_data.get("generate_npc_images", False),
                    generate_item_images=adv_data.get("generate_item_images", False),
                    selected_image_styles=adv_data.get("selected_image_styles")
                    or manifest_data.get("selected_image_styles", []),
                    selected_tone=adv_data.get("selected_tone")
                    or manifest_data.get("selected_tone"),
                    narrator_voice=normalize_voice(
                        adv_data.get("narrator_voice") or manifest_data.get("narrator_voice")
                    ),
                    quests=adv_data.get("quests") or manifest_data.get("quests", []),
                    awards=adv_data.get("awards") or manifest_data.get("awards", []),
                    status_effects=normalize_status_effects(
                        manifest_data.get("status_effects") or adv_data.get("status_effects")
                    ),
                    min_scenes=(
                        int(adv_data["min_scenes"])
                        if adv_data.get("min_scenes") is not None
                        else (
                            int(manifest_data["min_scenes"])
                            if manifest_data.get("min_scenes") is not None
                            else None
                        )
                    ),
                    max_scenes=(
                        int(adv_data["max_scenes"])
                        if adv_data.get("max_scenes") is not None
                        else (
                            int(manifest_data["max_scenes"])
                            if manifest_data.get("max_scenes") is not None
                            else None
                        )
                    ),
                    min_items=(
                        int(adv_data["min_items"])
                        if adv_data.get("min_items") is not None
                        else (
                            int(manifest_data["min_items"])
                            if manifest_data.get("min_items") is not None
                            else None
                        )
                    ),
                    max_items=(
                        int(adv_data["max_items"])
                        if adv_data.get("max_items") is not None
                        else (
                            int(manifest_data["max_items"])
                            if manifest_data.get("max_items") is not None
                            else None
                        )
                    ),
                    container_generation_enabled=(
                        adv_data.get("container_generation_enabled", True)
                        if "container_generation_enabled" in adv_data
                        else manifest_data.get("container_generation_enabled", True)
                    ),
                    scripts_generation_enabled=(
                        adv_data.get("scripts_generation_enabled", False)
                        if "scripts_generation_enabled" in adv_data
                        else manifest_data.get("scripts_generation_enabled", False)
                    ),
                    min_containers=(
                        int(adv_data["min_containers"])
                        if adv_data.get("min_containers") is not None
                        else (
                            int(manifest_data["min_containers"])
                            if manifest_data.get("min_containers") is not None
                            else None
                        )
                    ),
                    max_containers=(
                        int(adv_data["max_containers"])
                        if adv_data.get("max_containers") is not None
                        else (
                            int(manifest_data["max_containers"])
                            if manifest_data.get("max_containers") is not None
                            else None
                        )
                    ),
                    text_log_generation_enabled=(
                        adv_data.get("text_log_generation_enabled", True)
                        if "text_log_generation_enabled" in adv_data
                        else manifest_data.get("text_log_generation_enabled", True)
                    ),
                    min_text_logs=(
                        int(adv_data["min_text_logs"])
                        if adv_data.get("min_text_logs") is not None
                        else (
                            int(manifest_data["min_text_logs"])
                            if manifest_data.get("min_text_logs") is not None
                            else None
                        )
                    ),
                    max_text_logs=(
                        int(adv_data["max_text_logs"])
                        if adv_data.get("max_text_logs") is not None
                        else (
                            int(manifest_data["max_text_logs"])
                            if manifest_data.get("max_text_logs") is not None
                            else None
                        )
                    ),
                    min_quests=(
                        int(adv_data["min_quests"])
                        if adv_data.get("min_quests") is not None
                        else (
                            int(manifest_data["min_quests"])
                            if manifest_data.get("min_quests") is not None
                            else None
                        )
                    ),
                    max_quests=(
                        int(adv_data["max_quests"])
                        if adv_data.get("max_quests") is not None
                        else (
                            int(manifest_data["max_quests"])
                            if manifest_data.get("max_quests") is not None
                            else None
                        )
                    ),
                    quest_generation_enabled=(
                        adv_data.get("quest_generation_enabled", True)
                        if "quest_generation_enabled" in adv_data
                        else manifest_data.get("quest_generation_enabled", True)
                    ),
                    min_awards=(
                        int(adv_data["min_awards"])
                        if adv_data.get("min_awards") is not None
                        else (
                            int(manifest_data["min_awards"])
                            if manifest_data.get("min_awards") is not None
                            else None
                        )
                    ),
                    max_awards=(
                        int(adv_data["max_awards"])
                        if adv_data.get("max_awards") is not None
                        else (
                            int(manifest_data["max_awards"])
                            if manifest_data.get("max_awards") is not None
                            else None
                        )
                    ),
                    award_generation_enabled=(
                        adv_data.get("award_generation_enabled", False)
                        if "award_generation_enabled" in adv_data
                        else manifest_data.get("award_generation_enabled", False)
                    ),
                    plot=adv_data.get("plot") or manifest_data.get("plot"),
                    rules=adv_data.get("rules") or manifest_data.get("rules"),
                    intro_text=adv_data.get("intro_text") or manifest_data.get("intro_text"),
                    completed_condition=adv_data.get("completed_condition")
                    or manifest_data.get("completed_condition"),
                    gameover_condition=adv_data.get("gameover_condition")
                    or manifest_data.get("gameover_condition"),
                    completed_guard_expression=adv_data.get("completed_guard_expression")
                    or manifest_data.get("completed_guard_expression"),
                    gameover_guard_expression=adv_data.get("gameover_guard_expression")
                    or manifest_data.get("gameover_guard_expression"),
                    tts_director_notes=adv_data.get("tts_director_notes")
                    or manifest_data.get("tts_director_notes"),
                    starting_timestamp=adv_data.get("starting_timestamp")
                    or manifest_data.get("starting_timestamp", 0),
                    time_system=adv_data.get("time_system")
                    or manifest_data.get("time_system", "calendar"),
                    time_config=adv_data.get("time_config") or manifest_data.get("time_config"),
                    game_over_rules=adv_data.get("game_over_rules")
                    or manifest_data.get("game_over_rules"),
                    npc_conversations=normalize_conversation_settings(
                        adv_data.get("npc_conversations") or manifest_data.get("npc_conversations")
                    ),
                    features=normalize_features(
                        adv_data.get("features") or manifest_data.get("features")
                    ),
                    allow_dynamic_items=adv_data.get("allow_dynamic_items", False)
                    if "allow_dynamic_items" in adv_data
                    else (manifest_data.get("allow_dynamic_items", False)),
                    can_damage_npcs=adv_data.get("can_damage_npcs", True)
                    if "can_damage_npcs" in adv_data
                    else (manifest_data.get("can_damage_npcs", True)),
                    npcs_can_damage_protagonist=adv_data.get("npcs_can_damage_protagonist", True)
                    if "npcs_can_damage_protagonist" in adv_data
                    else (manifest_data.get("npcs_can_damage_protagonist", True)),
                    cover_source_adventure_id=adv_data.get("cover_source_adventure_id")
                    or manifest_data.get("cover_source_adventure_id"),
                    cover_source_adventure_name=adv_data.get("cover_source_adventure_name")
                    or manifest_data.get("cover_source_adventure_name"),
                    cover_similarity_percent=(
                        adv_data.get("cover_similarity_percent")
                        if "cover_similarity_percent" in adv_data
                        else manifest_data.get("cover_similarity_percent", 50)
                    ),
                    allow_reuse_source_assets=adv_data.get("allow_reuse_source_assets", True)
                    if "allow_reuse_source_assets" in adv_data
                    else manifest_data.get("allow_reuse_source_assets", True),
                    is_adventure_generator=adv_data.get("is_adventure_generator", False)
                    or manifest_data.get("is_adventure_generator", False),
                    is_ready=True,
                    creation_status="Ready",
                    original_manifest=manifest_data,
                    language=adv_data.get("language") or manifest_data.get("language"),
                    origin_id=origin_id,
                )

                apply_legacy_walkthrough(
                    new_template, adv_data.get("walkthrough") or manifest_data.get("walkthrough")
                )
                db.add(new_template)

                target_base_dir = _ensure_within_data_dir(
                    os.path.join(settings.DATA_DIR, "adventures", "library", new_template_id)
                )
                os.makedirs(target_base_dir, exist_ok=True)

                existing_images_mapping = extract_adz_assets(zip_file, target_base_dir)
                _apply_imported_media(
                    new_template, manifest_data, adv_data, existing_images_mapping
                )

                # Reconstruct world
                world_manifest = {
                    **_imported_characters(manifest_data, adv_data, existing_images_mapping),
                    "sections": manifest_sections(manifest_data),
                    "fast_travel_enabled": adv_data.get("fast_travel_enabled"),
                    # Both are kept in the stored manifest only (no template columns).
                    **{
                        key: adventure_field(manifest_data, key)
                        for key in ("sequence_progression_mode", "dynamic_generation")
                    },
                    "scenes": manifest_data.get("scenes", []),
                    "exits": manifest_data.get("exits", []),
                    "npcs": manifest_data.get("npcs", []),
                    "objects": manifest_data.get("objects", []),
                    "sequences": deepcopy(new_template.sequences or []),
                    "quests": manifest_data.get("quests") or adv_data.get("quests", []),
                    "awards": manifest_data.get("awards") or adv_data.get("awards", []),
                    "status_effects": deepcopy(new_template.status_effects or []),
                    "teaser": manifest_data.get("teaser") or adv_data.get("teaser"),
                    "cover_appearance": manifest_data.get("cover_appearance")
                    or adv_data.get("cover_appearance"),
                    "intro_text": manifest_data.get("intro_text") or adv_data.get("intro_text"),
                    "plot": manifest_data.get("plot") or adv_data.get("plot"),
                    "rules": manifest_data.get("rules") or adv_data.get("rules"),
                    "completed_condition": manifest_data.get("completed_condition")
                    or adv_data.get("completed_condition"),
                    "gameover_condition": manifest_data.get("gameover_condition")
                    or adv_data.get("gameover_condition"),
                    "completed_guard_expression": manifest_data.get("completed_guard_expression")
                    or adv_data.get("completed_guard_expression"),
                    "gameover_guard_expression": manifest_data.get("gameover_guard_expression")
                    or adv_data.get("gameover_guard_expression"),
                    "tts_director_notes": manifest_data.get("tts_director_notes")
                    or adv_data.get("tts_director_notes"),
                    "creator": adv_data.get("creator") or manifest_data.get("creator"),
                    "copyright": adv_data.get("copyright") or manifest_data.get("copyright"),
                    "license": adv_data.get("license") or manifest_data.get("license"),
                    "license_url": resolved_license_url,
                    "age_rating": new_template.age_rating,
                    "content_warnings": list(new_template.content_warnings or []),
                    "content_guidelines": new_template.content_guidelines,
                    # apply_manifest stores this dict as original_manifest, which is where the
                    # session reads world scripts and the init_script (tw.dialog handlers) from.
                    "scripts": manifest_data.get("scripts") or adv_data.get("scripts") or [],
                    "init_script": manifest_data.get("init_script")
                    or adv_data.get("init_script")
                    or "",
                    EXTENSIONS_KEY: manifest_extensions(manifest_data),
                }

                default_scene_id = (
                    manifest_data["scenes"][0]["id"] if manifest_data.get("scenes") else "START"
                )
                fill_start_scene_ids(
                    world_manifest["npcs"], default_scene_id, ("current_scene_id",)
                )
                fill_start_scene_ids(
                    world_manifest["objects"], default_scene_id, ("current_scene_id",)
                )

                image_urls = collect_existing_image_urls(manifest_data, existing_images_mapping)
                resolve_scene_variants(world_manifest["scenes"], existing_images_mapping)
                user = await load_owner(db, owner_id)

                await WorldGenerator.apply_manifest(
                    db=db,
                    template_id=new_template_id,
                    manifest_dict=world_manifest,
                    user=user,
                    existing_images=image_urls,
                )
                await premise.store_generated_premise(db, new_template, user)

                # apply_manifest toggles readiness during persistence; imports must remain ready.
                new_template.is_ready = True
                new_template.creation_status = "Ready"
                new_template.creation_error = None

                if adv_data.get("image_url") in existing_images_mapping:
                    new_template.image_url = existing_images_mapping[adv_data["image_url"]]
                else:
                    from backend.engine.media.media_engine import MediaEngine

                    new_template.image_url = await MediaEngine.generate_placeholder(
                        new_template_id,
                        new_template.title,
                        os.path.join(settings.DATA_DIR, "adventures", "library", new_template_id),
                        category="COVER",
                    )

                await db.commit()
                # Ensure thumbnails are generated for imported assets
                from backend.engine.media.media_engine import MediaEngine

                await MediaEngine.ensure_thumbnails(new_template_id)
                return True
        except (AdventureConflictError, AgeRatingPolicyError):
            raise
        except Exception:
            logger.exception("ADZ Import failed")
            await db.rollback()
            return False

    @staticmethod
    async def import_adv_manifest(
        db: AsyncSession,
        payload: dict[str, Any],
        owner_id: Optional[str] = None,
        allow_session: bool = True,
        overwrite: bool = False,
    ) -> bool:
        """Logic for pure .adv (JSON) import."""
        try:
            try:
                validate_manifest_version(payload, require_format=True)
            except ValueError as exc:
                logger.error("Invalid ADV format: %s", exc)
                return False

            await enforce_manifest_age_rating(db, payload)
            is_session = payload.get("type") == "SESSION_BUNDLE"
            title = (
                payload.get("adventure", {}).get("title")
                if is_session
                else payload.get("title", "Imported AdventureTemplate")
            )
            origin_id = manifest_origin_id(payload)

            await AdventureTemplateImporter._resolve_existing_template(
                db,
                owner_id,
                title,
                origin_id,
                payload.get("version")
                or (payload.get("adventure", {}).get("version") if is_session else None),
                overwrite,
            )
            user = await resolve_import_user(db, owner_id)

            if is_session and allow_session:
                return await AdventureTemplateImporter._import_session_bundle(
                    db, payload, user, origin_id
                )
            return await AdventureTemplateImporter._import_blueprint(
                db, payload, owner_id, user, origin_id
            )
        except (AdventureConflictError, AgeRatingPolicyError):
            raise
        except Exception:
            logger.exception("ADV Import failed")
            await db.rollback()
            return False

    @staticmethod
    async def _import_session_bundle(
        db: AsyncSession, data: dict[str, Any], user: Any, origin_id: Optional[str]
    ) -> bool:
        """Import a SESSION_BUNDLE payload: template, world and (if present) the saved session."""
        old_adv = data["adventure"]

        new_template = AdventureTemplate(
            id=generate_adventure_id(old_adv["title"]),
            owner_id=user.id,
            title=old_adv["title"],
            teaser=old_adv.get("teaser"),
            version=old_adv.get("version"),
            sequences=old_adv.get("sequences") or data.get("sequences"),
            creator=old_adv.get("creator"),
            copyright=old_adv.get("copyright"),
            license=old_adv.get("license"),
            license_url=_resolve_license_url(old_adv.get("license_url"), old_adv.get("license")),
            trailer_url=old_adv.get("trailer_url"),
            banner_text=manifest_banner_text(data),
            age_rating=manifest_age_rating(data),
            content_warnings=manifest_content_warnings(data),
            content_guidelines=manifest_content_guidelines(data),
            original_prompt=old_adv.get("original_prompt") or old_adv.get("context"),
            premise=premise.manifest_premise(old_adv, data) or None,
            image_url=old_adv.get("image_url"),
            strict_rules=old_adv.get("strict_rules", True),
            rule_enforcement_mode=old_adv.get("rule_enforcement_mode")
            or data.get("rule_enforcement_mode")
            or "rpg",
            time_per_turn=old_adv.get("time_per_turn", 10),
            pacing_minutes=old_adv.get("pacing_minutes", 5),
            max_time_per_turn=old_adv.get("max_time_per_turn"),
            gm_time_control=_gm_time_control(old_adv),
            max_memory_turns=old_adv.get("max_memory_turns") or 10,
            clock_enabled=old_adv.get("clock_enabled", False),
            ui_theme=normalize_ui_theme(old_adv.get("ui_theme")),
            game_over_rules=old_adv.get("game_over_rules"),
            npc_conversations=normalize_conversation_settings(old_adv.get("npc_conversations")),
            features=normalize_features(old_adv.get("features")),
            quests=old_adv.get("quests", []),
            awards=old_adv.get("awards", []),
            status_effects=normalize_status_effects(
                data.get("status_effects") or old_adv.get("status_effects")
            ),
            original_manifest=old_adv.get("original_manifest"),
            plot=old_adv.get("plot"),
            rules=old_adv.get("rules"),
            intro_text=old_adv.get("intro_text"),
            completed_condition=old_adv.get("completed_condition"),
            gameover_condition=old_adv.get("gameover_condition"),
            tts_director_notes=old_adv.get("tts_director_notes"),
            starting_timestamp=old_adv.get("starting_timestamp", 0),
            time_system=old_adv.get("time_system", "calendar"),
            time_config=old_adv.get("time_config"),
            allow_dynamic_items=old_adv.get("allow_dynamic_items", False),
            can_damage_npcs=old_adv.get("can_damage_npcs", True),
            npcs_can_damage_protagonist=old_adv.get("npcs_can_damage_protagonist", True),
            cover_source_adventure_id=old_adv.get("cover_source_adventure_id"),
            cover_source_adventure_name=old_adv.get("cover_source_adventure_name"),
            cover_similarity_percent=old_adv.get("cover_similarity_percent", 50),
            allow_reuse_source_assets=old_adv.get("allow_reuse_source_assets", True),
            min_scenes=old_adv.get("min_scenes")
            if old_adv.get("min_scenes") is not None
            else data.get("min_scenes"),
            max_scenes=old_adv.get("max_scenes")
            if old_adv.get("max_scenes") is not None
            else data.get("max_scenes"),
            min_items=old_adv.get("min_items")
            if old_adv.get("min_items") is not None
            else data.get("min_items"),
            max_items=old_adv.get("max_items")
            if old_adv.get("max_items") is not None
            else data.get("max_items"),
            container_generation_enabled=old_adv.get("container_generation_enabled", True)
            if "container_generation_enabled" in old_adv
            else data.get("container_generation_enabled", True),
            scripts_generation_enabled=old_adv.get("scripts_generation_enabled", False)
            if "scripts_generation_enabled" in old_adv
            else data.get("scripts_generation_enabled", False),
            min_containers=old_adv.get("min_containers")
            if old_adv.get("min_containers") is not None
            else data.get("min_containers"),
            max_containers=old_adv.get("max_containers")
            if old_adv.get("max_containers") is not None
            else data.get("max_containers"),
            text_log_generation_enabled=old_adv.get("text_log_generation_enabled", True)
            if "text_log_generation_enabled" in old_adv
            else data.get("text_log_generation_enabled", True),
            min_text_logs=old_adv.get("min_text_logs")
            if old_adv.get("min_text_logs") is not None
            else data.get("min_text_logs"),
            max_text_logs=old_adv.get("max_text_logs")
            if old_adv.get("max_text_logs") is not None
            else data.get("max_text_logs"),
            min_quests=old_adv.get("min_quests")
            if old_adv.get("min_quests") is not None
            else data.get("min_quests"),
            max_quests=old_adv.get("max_quests")
            if old_adv.get("max_quests") is not None
            else data.get("max_quests"),
            quest_generation_enabled=old_adv.get("quest_generation_enabled", True)
            if "quest_generation_enabled" in old_adv
            else data.get("quest_generation_enabled", True),
            min_awards=old_adv.get("min_awards")
            if old_adv.get("min_awards") is not None
            else data.get("min_awards"),
            max_awards=old_adv.get("max_awards")
            if old_adv.get("max_awards") is not None
            else data.get("max_awards"),
            award_generation_enabled=old_adv.get("award_generation_enabled", False)
            if "award_generation_enabled" in old_adv
            else data.get("award_generation_enabled", False),
            language=old_adv.get("language") or data.get("language"),
            origin_id=origin_id,
            is_adventure_generator=old_adv.get("is_adventure_generator", False),
            is_ready=True,
            creation_status="Ready",
        )

        apply_legacy_walkthrough(new_template, old_adv.get("walkthrough"))
        db.add(new_template)
        await db.flush()

        await WorldGenerator.apply_manifest(db, new_template.id, data, user=user)
        await premise.store_generated_premise(db, new_template, user)

        # Imported session bundles should not enter generation polling state.
        new_template.is_ready = True
        new_template.creation_status = "Ready"
        new_template.creation_error = None

        old_state = data.get("game_state") or data.get("session_state")
        old_avatar = data.get("avatar")
        if old_state and old_avatar:
            new_avatar = Avatar(
                user_id=user.id,
                template_id=new_template.id,
                name=old_avatar["name"],
                role=old_avatar.get("role"),
                description=old_avatar.get("description"),
                profile_image=old_avatar.get("profile_image"),
                hp=old_avatar["hp"],
                max_hp=old_avatar.get("max_hp", old_avatar["hp"]),
                stamina=old_avatar["stamina"],
                max_stamina=old_avatar.get("max_stamina", old_avatar["stamina"]),
                mana=old_avatar["mana"],
                max_mana=old_avatar.get("max_mana", old_avatar["mana"]),
                strength=old_avatar.get("strength", 10),
                dexterity=old_avatar.get("dexterity", 10),
                intelligence=old_avatar.get("intelligence", 10),
                wisdom=old_avatar.get("wisdom", 10),
                charisma=old_avatar.get("charisma", 10),
                armor_class=old_avatar.get("armor_class", 10),
                exp=old_avatar.get("exp", 0),
                goal=old_avatar.get("goal", ""),
                character=old_avatar.get("character", ""),
                appearance=clean_appearance(old_avatar.get("appearance")),
                voice=old_avatar.get("voice"),
                stats=old_avatar["stats"],
                inventory=old_avatar["inventory"],
                equipment=normalize_equipment_keys(old_avatar.get("equipment")),
                status_effects=old_avatar.get("status_effects", []),
            )
            db.add(new_avatar)
            await db.flush()

            new_sess = GameSession(
                id=generate_session_id(new_template.title or old_adv.get("title") or "session"),
                user_id=user.id,
                avatar_id=new_avatar.id,
                template_id=new_template.id,
                adventure_title=new_template.title,
                adventure_image_url=new_template.image_url,
            )
            db.add(new_sess)
            await db.flush()

            restored_entity_states = old_state.get("entity_states", {})
            if not isinstance(restored_entity_states, dict):
                restored_entity_states = {}
            restored_entity_states = deepcopy(restored_entity_states)
            restored_entity_states.setdefault(
                "__manifest_snapshot__",
                {
                    "adventure": {
                        "id": new_template.id,
                        "title": new_template.title,
                        "version": new_template.version,
                        "image_url": new_template.image_url,
                        "strict_rules": new_template.strict_rules,
                        "rule_enforcement_mode": new_template.rule_enforcement_mode,
                        "time_per_turn": new_template.time_per_turn,
                        "clock_enabled": new_template.clock_enabled,
                        "time_system": new_template.time_system,
                        "time_config": deepcopy(new_template.time_config or {}),
                        "selected_tone": deepcopy(new_template.selected_tone or {}),
                        "narrator_voice": deepcopy(new_template.narrator_voice),
                        "ui_theme": deepcopy(new_template.ui_theme),
                        "selected_image_styles": deepcopy(new_template.selected_image_styles or []),
                        "quests": deepcopy(new_template.quests or []),
                        "awards": deepcopy(new_template.awards or []),
                        "status_effects": deepcopy(new_template.status_effects or []),
                        "plot": new_template.plot,
                        "rules": new_template.rules,
                        "intro_text": new_template.intro_text,
                        "completed_condition": new_template.completed_condition,
                        "gameover_condition": new_template.gameover_condition,
                        "tts_director_notes": new_template.tts_director_notes,
                        "original_prompt": new_template.original_prompt,
                        "allow_dynamic_items": new_template.allow_dynamic_items,
                        "is_adventure_generator": new_template.is_adventure_generator,
                    },
                    "original_manifest": deepcopy(new_template.original_manifest or {}),
                },
            )

            db.add(
                SessionState(
                    session_id=new_sess.id,
                    current_scene_id=old_state.get("scene_id")
                    or old_state.get("current_scene_id")
                    or "START",
                    in_game_time=old_state.get("in_game_time", 0),
                    inventory=old_state.get("inventory", []),
                    entity_states=restored_entity_states,
                    exit_states=old_state.get("exit_states", {}),
                    discovered_scenes=old_state.get("discovered_scenes", []),
                )
            )

        await db.commit()
        # Ensure thumbnails are generated for imported assets
        from backend.engine.media.media_engine import MediaEngine

        await MediaEngine.ensure_thumbnails(new_template.id)
        return True

    @staticmethod
    async def _import_blueprint(
        db: AsyncSession,
        payload: dict[str, Any],
        owner_id: Optional[str],
        user: Any,
        origin_id: Optional[str],
    ) -> bool:
        """Import a plain .adv blueprint manifest."""
        manifest = payload.get("original_manifest") or payload.get("manifest") or payload
        adv_meta = payload.get("adventure") or payload

        enforcement_mode = (
            adv_meta.get("rule_enforcement_mode") or manifest.get("rule_enforcement_mode") or "rpg"
        )
        is_strict = (
            adv_meta.get("strict_rules")
            if "strict_rules" in adv_meta
            else (
                manifest.get("strict_rules")
                if "strict_rules" in manifest
                else (enforcement_mode != "chat")
            )
        )

        new_template = AdventureTemplate(
            id=generate_adventure_id(
                adv_meta.get("title") or manifest.get("title") or "Imported Blueprint"
            ),
            owner_id=owner_id,
            title=adv_meta.get("title") or manifest.get("title") or "Imported Blueprint",
            teaser=adv_meta.get("teaser") or manifest.get("teaser"),
            version=adv_meta.get("version") or manifest.get("version"),
            sequences=adv_meta.get("sequences") or manifest.get("sequences"),
            creator=adv_meta.get("creator") or manifest.get("creator"),
            copyright=adv_meta.get("copyright") or manifest.get("copyright"),
            license=adv_meta.get("license") or manifest.get("license"),
            license_url=_resolve_license_url(
                adv_meta.get("license_url") or manifest.get("license_url"),
                adv_meta.get("license") or manifest.get("license"),
            ),
            trailer_url=adv_meta.get("trailer_url") or manifest.get("trailer_url"),
            banner_text=manifest_banner_text(payload),
            age_rating=manifest_age_rating(payload),
            content_warnings=manifest_content_warnings(payload),
            content_guidelines=manifest_content_guidelines(payload),
            original_prompt=adv_meta.get("original_prompt")
            or adv_meta.get("context")
            or manifest.get("description")
            or "Restored from blueprint.",
            premise=premise.manifest_premise(adv_meta, manifest) or None,
            image_url=adv_meta.get("image_url") or manifest.get("image_url"),
            strict_rules=is_strict,
            rule_enforcement_mode=enforcement_mode,
            time_per_turn=adv_meta.get("time_per_turn", 5),
            pacing_minutes=adv_meta.get("pacing_minutes", 5),
            max_time_per_turn=adv_meta.get("max_time_per_turn")
            or manifest.get("max_time_per_turn"),
            gm_time_control=_gm_time_control(adv_meta, manifest),
            game_over_rules=adv_meta.get("game_over_rules") or manifest.get("game_over_rules"),
            npc_conversations=normalize_conversation_settings(
                adv_meta.get("npc_conversations") or manifest.get("npc_conversations")
            ),
            features=normalize_features(adv_meta.get("features") or manifest.get("features")),
            max_memory_turns=adv_meta.get("max_memory_turns")
            or manifest.get("max_memory_turns")
            or 10,
            clock_enabled=adv_meta.get("clock_enabled", False),
            ui_theme=normalize_ui_theme(adv_meta.get("ui_theme") or manifest.get("ui_theme")),
            selected_image_styles=adv_meta.get("selected_image_styles")
            or manifest.get("selected_image_styles", []),
            selected_tone=adv_meta.get("selected_tone") or manifest.get("selected_tone"),
            narrator_voice=normalize_voice(
                adv_meta.get("narrator_voice") or manifest.get("narrator_voice")
            ),
            quests=adv_meta.get("quests") or manifest.get("quests") or [],
            awards=adv_meta.get("awards") or manifest.get("awards") or [],
            status_effects=normalize_status_effects(
                manifest.get("status_effects") or adv_meta.get("status_effects")
            ),
            original_manifest=manifest,
            plot=adv_meta.get("plot") or manifest.get("plot"),
            rules=adv_meta.get("rules") or manifest.get("rules"),
            intro_text=adv_meta.get("intro_text") or manifest.get("intro_text"),
            completed_condition=adv_meta.get("completed_condition")
            or manifest.get("completed_condition"),
            gameover_condition=adv_meta.get("gameover_condition")
            or manifest.get("gameover_condition"),
            completed_guard_expression=adv_meta.get("completed_guard_expression")
            or manifest.get("completed_guard_expression"),
            gameover_guard_expression=adv_meta.get("gameover_guard_expression")
            or manifest.get("gameover_guard_expression"),
            tts_director_notes=adv_meta.get("tts_director_notes")
            or manifest.get("tts_director_notes"),
            starting_timestamp=adv_meta.get("starting_timestamp")
            or manifest.get("starting_timestamp", 0),
            time_system=adv_meta.get("time_system") or manifest.get("time_system", "calendar"),
            time_config=adv_meta.get("time_config") or manifest.get("time_config"),
            allow_dynamic_items=adv_meta.get("allow_dynamic_items", False)
            if "allow_dynamic_items" in adv_meta
            else (manifest.get("allow_dynamic_items", False)),
            can_damage_npcs=adv_meta.get("can_damage_npcs", True)
            if "can_damage_npcs" in adv_meta
            else (manifest.get("can_damage_npcs", True)),
            npcs_can_damage_protagonist=adv_meta.get("npcs_can_damage_protagonist", True)
            if "npcs_can_damage_protagonist" in adv_meta
            else (manifest.get("npcs_can_damage_protagonist", True)),
            cover_source_adventure_id=adv_meta.get("cover_source_adventure_id")
            or manifest.get("cover_source_adventure_id"),
            cover_source_adventure_name=adv_meta.get("cover_source_adventure_name")
            or manifest.get("cover_source_adventure_name"),
            cover_similarity_percent=(
                adv_meta.get("cover_similarity_percent")
                if "cover_similarity_percent" in adv_meta
                else manifest.get("cover_similarity_percent", 50)
            ),
            allow_reuse_source_assets=adv_meta.get("allow_reuse_source_assets", True)
            if "allow_reuse_source_assets" in adv_meta
            else manifest.get("allow_reuse_source_assets", True),
            min_scenes=adv_meta.get("min_scenes")
            if adv_meta.get("min_scenes") is not None
            else manifest.get("min_scenes"),
            max_scenes=adv_meta.get("max_scenes")
            if adv_meta.get("max_scenes") is not None
            else manifest.get("max_scenes"),
            min_items=adv_meta.get("min_items")
            if adv_meta.get("min_items") is not None
            else manifest.get("min_items"),
            max_items=adv_meta.get("max_items")
            if adv_meta.get("max_items") is not None
            else manifest.get("max_items"),
            container_generation_enabled=adv_meta.get("container_generation_enabled", True)
            if "container_generation_enabled" in adv_meta
            else manifest.get("container_generation_enabled", True),
            scripts_generation_enabled=adv_meta.get("scripts_generation_enabled", False)
            if "scripts_generation_enabled" in adv_meta
            else manifest.get("scripts_generation_enabled", False),
            min_containers=adv_meta.get("min_containers")
            if adv_meta.get("min_containers") is not None
            else manifest.get("min_containers"),
            max_containers=adv_meta.get("max_containers")
            if adv_meta.get("max_containers") is not None
            else manifest.get("max_containers"),
            text_log_generation_enabled=adv_meta.get("text_log_generation_enabled", True)
            if "text_log_generation_enabled" in adv_meta
            else manifest.get("text_log_generation_enabled", True),
            min_text_logs=adv_meta.get("min_text_logs")
            if adv_meta.get("min_text_logs") is not None
            else manifest.get("min_text_logs"),
            max_text_logs=adv_meta.get("max_text_logs")
            if adv_meta.get("max_text_logs") is not None
            else manifest.get("max_text_logs"),
            min_quests=adv_meta.get("min_quests")
            if adv_meta.get("min_quests") is not None
            else manifest.get("min_quests"),
            max_quests=adv_meta.get("max_quests")
            if adv_meta.get("max_quests") is not None
            else manifest.get("max_quests"),
            quest_generation_enabled=adv_meta.get("quest_generation_enabled", True)
            if "quest_generation_enabled" in adv_meta
            else manifest.get("quest_generation_enabled", True),
            min_awards=adv_meta.get("min_awards")
            if adv_meta.get("min_awards") is not None
            else manifest.get("min_awards"),
            max_awards=adv_meta.get("max_awards")
            if adv_meta.get("max_awards") is not None
            else manifest.get("max_awards"),
            award_generation_enabled=adv_meta.get("award_generation_enabled", False)
            if "award_generation_enabled" in adv_meta
            else manifest.get("award_generation_enabled", False),
            language=adv_meta.get("language") or manifest.get("language"),
            origin_id=origin_id,
            is_adventure_generator=adv_meta.get("is_adventure_generator", False),
            is_ready=True,
            creation_status="Ready",
        )

        apply_legacy_walkthrough(
            new_template, adv_meta.get("walkthrough") or manifest.get("walkthrough")
        )
        db.add(new_template)
        await db.flush()

        if not new_template.image_url:
            from backend.engine.media.media_engine import MediaEngine

            new_template.image_url = await MediaEngine.generate_placeholder(
                new_template.id,
                new_template.title,
                os.path.join(settings.DATA_DIR, "adventures", "library", new_template.id),
                category="COVER",
            )
            await db.flush()

        # Prepare manifest for apply_manifest to ensure protagonist has starting items
        if "protagonist" in manifest:
            p = manifest["protagonist"]
            p.setdefault("starting_inventory", p.get("inventory", []))
            p.setdefault("starting_equipment", p.get("equipment", {}))

        default_scene_id = (
            manifest.get("scenes", [{}])[0].get("id") if manifest.get("scenes") else "START"
        )
        fill_start_scene_ids(
            manifest.get("npcs", []), default_scene_id, ("current_scene_id", "scene_id")
        )
        fill_start_scene_ids(
            manifest.get("objects", []), default_scene_id, ("current_scene_id", "scene_id")
        )

        await WorldGenerator.apply_manifest(db, new_template.id, manifest, user=user)
        await premise.store_generated_premise(db, new_template, user)

        # Imports populate world data directly; mark template as fully ready.
        new_template.is_ready = True
        new_template.creation_status = "Ready"
        new_template.creation_error = None
        await db.commit()
        # Ensure thumbnails are generated for imported assets
        from backend.engine.media.media_engine import MediaEngine

        await MediaEngine.ensure_thumbnails(new_template.id)
        return True
