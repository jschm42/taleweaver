"""
World generation orchestrator (facade).

This module is the public entry point for world generation. The actual
implementation is split across focused sub-modules:

- ``backend.engine.world.world_schemas``      — Pydantic schemas for LLM output.
- ``backend.engine.world.world_prompt_builder`` — Builds the LLM system/user prompts.
- ``backend.engine.world.world_manifest_applier`` — Persists the manifest to the DB.

All previously public symbols are re-exported here so existing imports remain
unaffected.
"""

import datetime
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, Literal, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.adventure_identity import new_origin_id
from backend.core.api_keys import (
    KEYLESS_PROVIDERS,
    PersonalKeyRequiredError,
    has_api_key,
    is_blocked,
    key_source,
)
from backend.core.config import settings
from backend.core.llm_logger import log_structured_event
from backend.core.llm_router import GameMasterLLM
from backend.core.style_catalog import resolve_tone_instruction
from backend.engine.adventures import premise
from backend.engine.blueprint import Blueprint, apply_blueprint, prepare_blueprint

# --- Re-exports so existing imports stay valid ---
from backend.engine.rules.award_keys import normalize_new_award_keys
from backend.engine.rules.exit_access import switch_clock_on_for_hours
from backend.engine.rules.npc_routines import switch_clock_on_for_routines
from backend.engine.rules.resting import switch_clock_on_for_time_skips
from backend.engine.rules.spawners import switch_clock_on_for_spawners
from backend.engine.world.world_schemas import (  # noqa: F401
    AwardTemplateSchema,
    EquipmentSchema,
    ProtagonistSchema,
    QuestSchema,
    WorldExitSchema,
    WorldManifesto,
    WorldNPCSchema,
    WorldObjectSchema,
    WorldSceneSchema,
)
from backend.models.adventure_template import AdventureTemplate, GenerationCancelled
from backend.models.user import User
from backend.utils.path_security import sanitize_path_component
from backend.utils.text_utils import slugify, unescape_line_breaks

logger = logging.getLogger(__name__)

IMAGE_MODERATION_MARKERS = (
    "safety filter",
    "content moderated",
    "moderated",
    "content policy",
    "policy violation",
    "blocked by safety",
    "responsible ai",
    "prompt blocked",
)


# ---------------------------------------------------------------------------
# Module-level utilities (kept here: used by tests & other modules directly)
# ---------------------------------------------------------------------------


def is_image_moderation_error(error: Exception | str | None) -> bool:
    if error is None:
        return False
    message = str(error).lower()
    return any(marker in message for marker in IMAGE_MODERATION_MARKERS)


def _image_generation_timeout_seconds() -> float:
    raw_timeout = getattr(settings, "IMAGE_GENERATION_TIMEOUT_SECONDS", 600)
    try:
        timeout = float(raw_timeout)
    except (TypeError, ValueError):
        timeout = 120.0
    return max(10.0, timeout)


def _check_image_provider_credentials(provider: str, user: User, model_type: str) -> None:
    if provider in KEYLESS_PROVIDERS:
        return
    keys = user.encrypted_api_keys or {}
    if is_blocked(keys, provider):
        raise PersonalKeyRequiredError(provider, key_source(keys, provider))
    if not has_api_key(keys, provider):
        raise ValueError(f"API key missing for {model_type} image provider '{provider}'.")


def _validate_t2i_prerequisites(
    user: Optional[User],
    *,
    need_scene_images: bool,
    need_npc_images: bool,
    need_item_images: bool,
    need_protagonist_image: bool,
) -> None:
    if not user:
        return
    needs_any_images = (
        need_scene_images or need_npc_images or need_item_images or need_protagonist_image
    )
    if not needs_any_images:
        return

    t2i_settings = user.t2i_settings or {}
    if not t2i_settings:
        raise ValueError(
            "Image generation is enabled, but no image settings are configured. "
            "Open Settings and configure Text-to-Image provider and models."
        )

    if need_scene_images:
        model = (t2i_settings.get("advanced_model") or "").strip()
        if not model:
            raise ValueError(
                "Image generation is enabled for scenes, but advanced_model is missing."
            )
        provider = (
            t2i_settings.get("advanced_model_provider") or t2i_settings.get("provider", "openai")
        ).lower()
        _check_image_provider_credentials(provider, user, "advanced")

    if need_npc_images or need_item_images or need_protagonist_image:
        model = (t2i_settings.get("simple_model") or "").strip()
        if not model:
            raise ValueError(
                "Image generation is enabled for portraits/items, but simple_model is missing."
            )
        provider = (
            t2i_settings.get("simple_model_provider") or t2i_settings.get("provider", "openai")
        ).lower()
        _check_image_provider_credentials(provider, user, "simple")


async def _publish_generation_status(
    db: AsyncSession,
    adventure: Optional[AdventureTemplate],
    status: str,
) -> None:
    """Persist live status text; raise GenerationCancelled if user cancelled."""
    if not adventure:
        return
    await db.refresh(adventure)
    if adventure.creation_status == "Cancelled":
        raise GenerationCancelled("Generation was cancelled by the user.")
    adventure.creation_status = status  # type: ignore[assignment]
    logs = list(adventure.generation_logs or [])
    logs.append(
        {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "type": "status",
            "content": status,
        }
    )
    adventure.generation_logs = logs  # type: ignore[assignment]
    await db.commit()
    await db.refresh(adventure)


async def _log_image_generation(
    db: AsyncSession,
    adventure: Optional[AdventureTemplate],
    prompt: str,
    image_url: str,
) -> None:
    """Log AI-generated image prompt and URL."""
    if not adventure or not image_url or image_url.startswith("assets/"):
        return
    logs = list(adventure.generation_logs or [])
    logs.append(
        {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "type": "image_generation",
            "content": prompt,
            "image_url": image_url,
        }
    )
    adventure.generation_logs = logs  # type: ignore[assignment]
    await db.commit()
    await db.refresh(adventure)


async def _log_reused_asset(
    db: AsyncSession,
    adventure: Optional[AdventureTemplate],
    entity_name: str,
    image_url: str,
) -> None:
    """Log reused/copied visual asset."""
    if not adventure or not image_url or image_url.startswith("assets/"):
        return
    logs = list(adventure.generation_logs or [])
    logs.append(
        {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "type": "image_generation",
            "content": f"Reused source asset: {entity_name}",
            "image_url": image_url,
        }
    )
    adventure.generation_logs = logs  # type: ignore[assignment]
    await db.commit()
    await db.refresh(adventure)


async def _publish_generation_status_with_callback(
    db: AsyncSession,
    adventure: Optional[AdventureTemplate],
    status: str,
    status_callback: Optional[Callable[[str], Awaitable[None]]] = None,
) -> None:
    """Persist generation status and optionally forward it to an external observer."""
    await _publish_generation_status(db, adventure, status)
    if status_callback:
        try:
            await status_callback(status)
        except Exception as exc:
            logger.warning("Generation status callback failed for %s: %s", status, exc)


def _uses_ollama_t2i(user: Optional[User]) -> bool:
    if not user:
        return False
    t2i_settings = user.t2i_settings or {}
    return (t2i_settings.get("provider") or "").lower() == "ollama"


def _normalize_text_log_content(
    raw_content: Any,
    description_fallback: Any = "",
    name_fallback: Any = "",
) -> str:
    """Normalize readable text while preserving paragraph breaks and enforcing length."""
    content = str(raw_content or "")
    if not content.strip():
        content = str(description_fallback or "")
    content = unescape_line_breaks(content).replace("\r\n", "\n").replace("\r", "\n")
    normalized_lines = [line.rstrip() for line in content.split("\n")]
    normalized = "\n".join(normalized_lines).strip()
    if not normalized:
        safe_name = str(name_fallback or "This note").strip() or "This note"
        normalized = f"{safe_name} contains faded but readable notes."
    return normalized[:500]


def _normalize_unlock_requirements(
    raw_code: Any,
    raw_item: Any,
    raw_rule: Any,
) -> tuple[str, str, str]:
    """Normalize unlock requirements and enforce mutual exclusivity (code > item > rule)."""
    code_to_unlock = str(raw_code or "").strip()
    item_to_unlock = str(raw_item or "").strip().upper()
    rule_to_unlock = str(raw_rule or "").strip()

    if code_to_unlock:
        code_to_unlock = code_to_unlock[:32]
        item_to_unlock = ""
        rule_to_unlock = ""
    elif item_to_unlock:
        item_to_unlock = slugify(item_to_unlock).upper().replace("-", "_")[:64]
        code_to_unlock = ""
        rule_to_unlock = ""
    elif rule_to_unlock:
        rule_to_unlock = rule_to_unlock[:500]
        code_to_unlock = ""
        item_to_unlock = ""
    else:
        code_to_unlock = ""
        item_to_unlock = ""
        rule_to_unlock = ""

    return code_to_unlock, item_to_unlock, rule_to_unlock


def _extract_item_id(entry: Any) -> Optional[str]:
    if isinstance(entry, str):
        normalized = entry.strip()
        return normalized or None
    if isinstance(entry, dict):
        for key in ("id", "item_id", "object_id"):
            value = entry.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _normalize_container_inventory(
    raw_inventory: Any, object_ids_set: set[str], container_id: str
) -> list[str]:
    if not isinstance(raw_inventory, list):
        return []
    normalized: list[str] = []
    for entry in raw_inventory:
        item_id = _extract_item_id(entry)
        if not item_id or item_id not in object_ids_set or item_id == container_id:
            continue
        if item_id not in normalized:
            normalized.append(item_id)
    return normalized


def _ensure_containers_have_minimum_inventory(objects: list[dict[str, Any]]) -> None:
    """Ensure every generated CONTAINER references at least one item ID in inventory.

    Only reuses existing valid item IDs; never fabricates new items.
    """
    if not isinstance(objects, list) or not objects:
        return

    container_objs = [
        obj
        for obj in objects
        if isinstance(obj, dict) and str(obj.get("item_type") or "").upper() == "CONTAINER"
    ]
    if not container_objs:
        return

    valid_objects = [obj for obj in objects if isinstance(obj, dict)]
    seen_ids = {
        str(obj.get("id") or "").strip()
        for obj in valid_objects
        if str(obj.get("id") or "").strip()
    }
    candidate_item_ids = [
        str(obj.get("id") or "").strip()
        for obj in valid_objects
        if str(obj.get("id") or "").strip()
        and str(obj.get("item_type") or "").upper() != "CONTAINER"
    ]

    assigned_ids: set[str] = set()
    for container in container_objs:
        container_id = str(container.get("id") or "").strip()
        normalized = _normalize_container_inventory(
            container.get("inventory"), seen_ids, container_id
        )
        container["inventory"] = normalized
        assigned_ids.update(normalized)

    unassigned_candidates = [iid for iid in candidate_item_ids if iid not in assigned_ids]
    for container in container_objs:
        if container.get("inventory") or not unassigned_candidates:
            continue
        chosen_item_id = unassigned_candidates.pop(0)
        container["inventory"] = [chosen_item_id]
        assigned_ids.add(chosen_item_id)


def _resolve_generator_provider_and_model(
    user: User, provider: Optional[str], model: Optional[str]
) -> tuple[str, str]:
    llm_settings = user.llm_settings or {}
    resolved_provider = (
        provider
        or llm_settings.get("generator_model_provider")
        or llm_settings.get("complex_model_provider")
        or llm_settings.get("small_model_provider")
        or llm_settings.get("preferred_provider")
    )
    resolved_model = (
        model
        or llm_settings.get("generator_model")
        or llm_settings.get("complex_model")
        or llm_settings.get("small_model")
        or "gpt-4o"
    )
    if not resolved_provider:
        raise ValueError(
            "No adventure generator LLM provider configured for this user. "
            "Open Settings -> Intelligence and set Generator Model Provider."
        )
    return resolved_provider, resolved_model


def _prepare_generation_config(
    user: User,
    template_id: str,
    cover_source_adventure_id: Optional[str],
    provider: Optional[str],
    model: Optional[str],
    *,
    generate_scene_images: bool,
    generate_npc_images: bool,
    generate_item_images: bool,
) -> tuple[str, str]:
    if not template_id or sanitize_path_component(template_id) != template_id:
        raise ValueError("Invalid template_id")
    if (
        cover_source_adventure_id
        and sanitize_path_component(cover_source_adventure_id) != cover_source_adventure_id
    ):
        raise ValueError("Invalid cover_source_adventure_id")
    resolved_provider, resolved_model = _resolve_generator_provider_and_model(user, provider, model)
    _validate_t2i_prerequisites(
        user,
        need_scene_images=generate_scene_images,
        need_npc_images=generate_npc_images,
        need_item_images=generate_item_images,
        need_protagonist_image=generate_scene_images,
    )
    return resolved_provider, resolved_model


async def _load_cover_source_assets(
    db: AsyncSession, cover_source_adventure_id: str
) -> Optional[dict[str, Any]]:
    from sqlalchemy import select  # noqa: PLC0415

    from backend.engine.characters.presets import find_preset  # noqa: PLC0415
    from backend.engine.characters.roster import load_roster  # noqa: PLC0415
    from backend.models.world_entity import WorldEntity, WorldScene  # noqa: PLC0415

    src_adv = await db.get(AdventureTemplate, cover_source_adventure_id)
    if not src_adv:
        return None

    characters, selection = await load_roster(db, src_adv)
    src_hero = find_preset(characters, selection["default_hero_id"]) or {}
    src_scene_res = await db.execute(
        select(WorldScene).where(WorldScene.template_id == cover_source_adventure_id)
    )
    src_scenes = [
        s for s in src_scene_res.scalars().all() if getattr(s, "session_id", None) is None
    ]
    src_entity_res = await db.execute(
        select(WorldEntity).where(WorldEntity.template_id == cover_source_adventure_id)
    )
    src_entities = [
        e for e in src_entity_res.scalars().all() if getattr(e, "session_id", None) is None
    ]
    return {
        "cover": src_adv.image_url,
        "protagonist": {
            "id": "PROTAGONIST",
            "name": src_hero.get("name") or "",
            "image_url": src_hero.get("profile_image"),
        },
        "scenes": [{"id": s.id, "name": s.label, "image_url": s.image_url} for s in src_scenes],
        "npcs": [
            {"id": e.id, "name": e.name, "image_url": e.image_url}
            for e in src_entities
            if e.entity_type == "NPC"
        ],
        "objects": [
            {"id": e.id, "name": e.name, "image_url": e.image_url}
            for e in src_entities
            if e.entity_type == "OBJECT"
        ],
    }


def _reset_container_to_pickable(obj: dict[str, Any]) -> None:
    obj["item_type"] = "PICKABLE"
    obj["inventory"] = []
    obj["code_to_unlock"] = ""
    obj["item_to_unlock"] = ""
    obj["rule_to_unlock"] = ""


def _postprocess_containers(
    objects: list[dict[str, Any]],
    container_generation_enabled: bool,
    max_containers: Optional[int],
) -> None:
    clamped_max_containers = (
        max(0, min(30, int(max_containers))) if max_containers is not None else 9999
    )
    container_indices = [
        idx
        for idx, obj in enumerate(objects)
        if isinstance(obj, dict) and str(obj.get("item_type", "")).upper() == "CONTAINER"
    ]
    if not container_generation_enabled:
        for idx in container_indices:
            _reset_container_to_pickable(objects[idx])
        return

    if len(container_indices) > clamped_max_containers:
        for idx in container_indices[clamped_max_containers:]:
            _reset_container_to_pickable(objects[idx])

    for idx in container_indices[:clamped_max_containers]:
        obj = objects[idx]
        code, item, rule = _normalize_unlock_requirements(
            obj.get("code_to_unlock"), obj.get("item_to_unlock"), obj.get("rule_to_unlock")
        )
        obj["code_to_unlock"] = code
        obj["item_to_unlock"] = item
        obj["rule_to_unlock"] = rule

    _ensure_containers_have_minimum_inventory(objects)


def _postprocess_readable_logs(
    objects: list[dict[str, Any]],
    text_log_generation_enabled: bool,
    max_text_logs: Optional[int],
) -> None:
    clamped_max_text_logs = (
        max(0, min(30, int(max_text_logs))) if max_text_logs is not None else 9999
    )
    readable_indices = [
        idx
        for idx, obj in enumerate(objects)
        if isinstance(obj, dict) and str(obj.get("item_type", "")).upper() == "READABLE"
    ]
    if not text_log_generation_enabled:
        for idx in readable_indices:
            obj = objects[idx]
            obj["item_type"] = "PICKABLE"
            obj["text_log_content"] = ""
            obj["text_log_format"] = ""
        return

    if len(readable_indices) > clamped_max_text_logs:
        for idx in readable_indices[clamped_max_text_logs:]:
            obj = objects[idx]
            obj["item_type"] = "PICKABLE"
            obj["text_log_content"] = ""
            obj["text_log_format"] = ""

    for idx in readable_indices[:clamped_max_text_logs]:
        obj = objects[idx]
        meta = obj.get("metadata_json") or {}
        obj["text_log_content"] = _normalize_text_log_content(
            obj.get("text_log_content") or meta.get("text_log_content"),
            obj.get("description"),
            obj.get("name"),
        )
        raw_format = (
            str(obj.get("text_log_format") or meta.get("text_log_format") or "DOCUMENT")
            .strip()
            .upper()
        )
        obj["text_log_format"] = (
            raw_format if raw_format in {"DOCUMENT", "SCROLL", "BOOK", "SIGN"} else "DOCUMENT"
        )


async def _update_generated_adventure_narrative(
    db: AsyncSession,
    template_id: str,
    manifest_dict: dict[str, Any],
    original_prompt: str,
    language: Optional[str],
    status_callback: Optional[Callable[[str], Awaitable[None]]],
) -> None:
    adventure = await db.get(AdventureTemplate, template_id)
    if not adventure:
        return
    await db.refresh(adventure)
    await _publish_generation_status_with_callback(
        db, adventure, "Building Scenes & Plot...", status_callback=status_callback
    )
    log_structured_event(
        "adventure.generation.status",
        template_id=template_id,
        status=adventure.creation_status,
        phase="apply_manifest",
    )
    adventure.teaser = manifest_dict.get("teaser") or ""  # type: ignore[assignment]
    adventure.original_prompt = original_prompt  # type: ignore[assignment]
    if language:
        adventure.language = language  # type: ignore[assignment]
    if not adventure.origin_id:
        adventure.origin_id = new_origin_id()  # type: ignore[assignment]
    if not adventure.original_manifest:
        adventure.original_manifest = manifest_dict  # type: ignore[assignment]
    await db.commit()


def _replace_ids_in_text(text: Any, object_ids: list[str]) -> Any:
    if not isinstance(text, str) or not text:
        return text
    for obj_id in object_ids:
        pattern = rf"(?<!##)\b{re.escape(obj_id)}\b"
        flags = re.IGNORECASE if "_" in obj_id else 0
        text = re.sub(pattern, f"##{obj_id}", text, flags=flags)
    return text


def _replace_fields_in_dict(target: Any, fields: tuple[str, ...], object_ids: list[str]) -> None:
    if not isinstance(target, dict):
        return
    for f in fields:
        if f in target:
            target[f] = _replace_ids_in_text(target[f], object_ids)


def _replace_fields_in_list(
    target_list: Any, fields: tuple[str, ...], object_ids: list[str]
) -> None:
    if not isinstance(target_list, list):
        return
    for item in target_list:
        _replace_fields_in_dict(item, fields, object_ids)


def _clean_sequence_item(seq: Any, object_ids: list[str]) -> None:
    if not isinstance(seq, dict):
        return
    _replace_fields_in_dict(
        seq, ("title", "description", "walkthrough", "end_condition"), object_ids
    )
    for hard_field in ("required_item_id", "required_scene_id", "required_defeated_npc_id"):
        val = str(seq.get(hard_field) or "").replace("##", "").strip()
        seq[hard_field] = (
            "" if val.upper() in ("NONE", "NULL", "UNDEFINED", "N/A", "FALSE") else val.upper()
        )


# ---------------------------------------------------------------------------
# WorldGenerator (public API facade)
# ---------------------------------------------------------------------------


def _resolve_blueprint_world_overrides(
    blueprint: Any,
    user: Optional[User],
    language: Optional[str],
    selected_tone: Optional[str],
    selected_image_styles: Optional[list[str]],
) -> tuple[Optional[str], Optional[str], Optional[list[Any]]]:
    if not blueprint:
        return language, selected_tone, selected_image_styles
    world_vals = blueprint.world_values()
    lang = world_vals.get("language") or language
    styles = world_vals.get("selected_image_styles") or selected_image_styles
    tone = selected_tone
    if world_vals.get("selected_tone"):
        tone = resolve_tone_instruction(
            world_vals["selected_tone"], (user.tone_catalog if user else None) or []
        )
    return lang, tone, styles


def _apply_blueprint_to_manifest(
    template_id: str, manifest_dict: dict[str, Any], blueprint: Blueprint
) -> None:
    """Write the blueprint's fixed values back over the LLM output."""
    violations = apply_blueprint(manifest_dict, blueprint)
    log_structured_event(
        "adventure.generation.blueprint_applied",
        template_id=template_id,
        block_count=len(blueprint.blocks),
        violations=violations,
    )


async def _store_missing_premise(db: AsyncSession, template_id: str, user: User) -> None:
    """Drafts the premise from the plot when the World-Builder wrote none; a failure never fails
    the generation."""
    adventure = await db.get(AdventureTemplate, template_id)
    if adventure is None:
        return
    if await premise.store_generated_premise(db, adventure, user):
        await db.commit()


def _switch_clock_on_where_needed(manifest: dict[str, Any]) -> None:
    """Routines, opening hours, spawner hours and time skips do nothing without the clock."""
    switch_clock_on_for_routines(manifest)
    switch_clock_on_for_hours(manifest)
    switch_clock_on_for_spawners(manifest)
    switch_clock_on_for_time_skips(manifest)


class WorldGenerator:
    @staticmethod
    def preprocess_manifest_object_ids(manifest_dict: dict) -> None:
        """Replace bare object-ID references in narrative text with ##OBJECTID tokens.

        Finds all object IDs in the manifest and annotates references to them
        in all narrative text fields so the GM can resolve them deterministically.
        """
        if not isinstance(manifest_dict, dict):
            return
        objects = manifest_dict.get("objects", [])
        if not isinstance(objects, list):
            return

        object_ids = [
            obj.get("id").strip()
            for obj in objects
            if isinstance(obj, dict) and isinstance(obj.get("id"), str) and obj.get("id").strip()
        ]
        if not object_ids:
            return

        object_ids.sort(key=len, reverse=True)

        _replace_fields_in_dict(
            manifest_dict,
            ("teaser", "plot", "rules", "intro_text", "completed_condition", "gameover_condition"),
            object_ids,
        )
        _replace_fields_in_dict(
            manifest_dict.get("protagonist"), ("description", "goal", "character"), object_ids
        )
        _replace_fields_in_list(manifest_dict.get("scenes"), ("description",), object_ids)
        _replace_fields_in_list(
            manifest_dict.get("exits"), ("label", "lock_description", "rule_to_unlock"), object_ids
        )
        _replace_fields_in_list(
            manifest_dict.get("npcs"),
            ("description", "goal", "character", "spatial_position", "reveal_rule"),
            object_ids,
        )
        _replace_fields_in_list(
            objects,
            (
                "description",
                "spatial_position",
                "reveal_rule",
                "text_log_content",
                "rule_to_unlock",
            ),
            object_ids,
        )
        _replace_fields_in_list(
            manifest_dict.get("quests"), ("title", "description", "goal", "impact"), object_ids
        )
        _replace_fields_in_list(
            manifest_dict.get("awards"), ("title", "description", "requirement"), object_ids
        )

        for seq in manifest_dict.get("sequences") or []:
            _clean_sequence_item(seq, object_ids)

    @staticmethod
    def _parse_sequence_block(i: int, block: str) -> dict[str, Any]:
        lines = [line.strip() for line in block.strip().split("\n") if line.strip()]
        title = lines[0] if lines else f"Sequence {i}"
        raw_lines = lines[1:] if len(lines) > 1 else []
        desc_lines: list[str] = []
        req_item = ""
        req_scene = ""
        req_defeated_npc = ""
        custom_end_condition = ""

        def _clean_id(raw_val: str) -> str:
            clean = raw_val.replace("##", "").strip().strip("\"'").strip()
            if clean.upper() in ("NONE", "NULL", "UNDEFINED", "N/A", "FALSE"):
                return ""
            return clean.upper()

        for line in raw_lines:
            item_match = re.match(
                r"^(?:required[_\s]+item(?:[_\s]+id)?|key[_\s]+item|item(?:[_\s]+id)?)\s*:\s*(.+)$",
                line,
                re.IGNORECASE,
            )
            scene_match = re.match(
                r"^(?:required[_\s]+scene(?:[_\s]+id)?|target[_\s]+scene|scene(?:[_\s]+id)?)\s*:\s*(.+)$",
                line,
                re.IGNORECASE,
            )
            npc_match = re.match(
                r"^(?:required[_\s]+defeated[_\s]+npc(?:[_\s]+id)?|defeated[_\s]+npc(?:[_\s]+id)?|defeat[_\s]+npc(?:[_\s]+id)?|defeat|npc[_\s]+to[_\s]+defeat)\s*:\s*(.+)$",
                line,
                re.IGNORECASE,
            )
            cond_match = re.match(
                r"^(?:end[_\s]+condition|completion[_\s]+condition|condition)\s*:\s*(.+)$",
                line,
                re.IGNORECASE,
            )

            if item_match:
                req_item = _clean_id(item_match.group(1))
            elif scene_match:
                req_scene = _clean_id(scene_match.group(1))
            elif npc_match:
                req_defeated_npc = _clean_id(npc_match.group(1))
            elif cond_match:
                custom_end_condition = cond_match.group(1).strip()
            else:
                desc_lines.append(line)

        desc = "\n".join(desc_lines) if desc_lines else "Follow the sequence blueprint."
        end_cond = custom_end_condition or "Complete the sequence objectives."
        return {
            "id": f"SEQ_{i}",
            "order": i,
            "title": title,
            "description": desc[:500],
            "walkthrough": desc,
            "end_condition": end_cond,
            "required_item_id": req_item,
            "required_scene_id": req_scene,
            "required_defeated_npc_id": req_defeated_npc,
            "exp_reward": 100,
        }

    @staticmethod
    def _extract_sequences_from_prompt(prompt_str: str) -> tuple[str, list[dict[str, Any]]]:
        if not prompt_str:
            return prompt_str, []
        seq_regex = re.compile(r"\[Sequence[\s:]*\d*\]", re.IGNORECASE)
        if not seq_regex.search(prompt_str):
            return prompt_str, []
        blocks = seq_regex.split(prompt_str)
        cleaned_prompt = blocks[0].strip()
        sequences = [
            WorldGenerator._parse_sequence_block(i, block)
            for i, block in enumerate(blocks[1:16], start=1)
        ]
        return cleaned_prompt, sequences

    @staticmethod
    async def generate_world(
        db: AsyncSession,
        user: User,
        template_id: str,
        title: str,
        original_prompt: str,
        sequences: Optional[list[dict[str, Any]]] = None,
        min_sequences: Optional[int] = None,
        max_sequences: Optional[int] = None,
        generation_strictness: Literal["strict", "creative"] = "creative",
        model: Optional[str] = None,
        provider: Optional[str] = None,
        generate_scene_images: bool = False,
        generate_npc_images: bool = False,
        generate_item_images: bool = False,
        automatic_npc_voice_assignment: bool = True,
        min_scenes: Optional[int] = None,
        max_scenes: Optional[int] = None,
        container_generation_enabled: bool = True,
        scripts_generation_enabled: bool = True,
        min_containers: Optional[int] = None,
        max_containers: Optional[int] = None,
        text_log_generation_enabled: bool = True,
        min_text_logs: Optional[int] = None,
        max_text_logs: Optional[int] = None,
        quest_generation_enabled: bool = True,
        min_quests: Optional[int] = None,
        max_quests: Optional[int] = None,
        min_items: Optional[int] = None,
        max_items: Optional[int] = None,
        award_generation_enabled: bool = True,
        min_awards: Optional[int] = None,
        max_awards: Optional[int] = None,
        can_damage_npcs: bool = True,
        npcs_can_damage_protagonist: bool = True,
        selected_image_styles: Optional[list[str]] = None,
        selected_tone: Optional[str] = None,
        language: Optional[str] = None,
        cover_source_manifest: Optional[dict[str, Any]] = None,
        cover_source_adventure_id: Optional[str] = None,
        cover_source_adventure_name: Optional[str] = None,
        cover_similarity_percent: int = 50,
        allow_reuse_source_assets: bool = True,
        status_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> None:
        """Call the LLM to generate a coherent world and persist it to the DB.

        Persists the result to the WorldScene, WorldExit, and WorldEntity tables.
        """

        from backend.engine.world.world_manifest_applier import apply_manifest  # noqa: PLC0415
        from backend.engine.world.world_prompt_builder import (  # noqa: PLC0415
            build_world_generation_prompts,
        )

        provider, model = _prepare_generation_config(
            user,
            template_id,
            cover_source_adventure_id,
            provider,
            model,
            generate_scene_images=generate_scene_images,
            generate_npc_images=generate_npc_images,
            generate_item_images=generate_item_images,
        )

        llm = GameMasterLLM(user, provider=provider, model_category="generator")

        log_structured_event(
            "adventure.generation.start",
            template_id=template_id,
            title=title,
            provider=provider,
            model=model,
            generate_scene_images=generate_scene_images,
            generate_npc_images=generate_npc_images,
            generate_item_images=generate_item_images,
            context_length=len(original_prompt or ""),
            has_cover_source=bool(cover_source_adventure_id),
            cover_similarity_percent=max(0, min(100, int(cover_similarity_percent or 0))),
            allow_reuse_source_assets=bool(allow_reuse_source_assets),
        )

        blueprint = prepare_blueprint(original_prompt or "")
        llm_prompt = original_prompt
        if blueprint:
            llm_prompt = blueprint.premise or title
            sequences = sequences or blueprint.sequences or None
        language, selected_tone, selected_image_styles = _resolve_blueprint_world_overrides(
            blueprint, user, language, selected_tone, selected_image_styles
        )

        system_prompt, user_prompt = build_world_generation_prompts(
            title=title,
            original_prompt=llm_prompt,
            sequences=sequences,
            generation_strictness=generation_strictness,
            language=language,
            selected_tone=selected_tone,
            automatic_npc_voice_assignment=automatic_npc_voice_assignment,
            can_damage_npcs=can_damage_npcs,
            npcs_can_damage_protagonist=npcs_can_damage_protagonist,
            quest_generation_enabled=quest_generation_enabled,
            min_scenes=min_scenes,
            max_scenes=max_scenes,
            min_sequences=min_sequences,
            max_sequences=max_sequences,
            min_quests=min_quests,
            max_quests=max_quests,
            award_generation_enabled=award_generation_enabled,
            min_awards=min_awards,
            max_awards=max_awards,
            container_generation_enabled=container_generation_enabled,
            scripts_generation_enabled=scripts_generation_enabled,
            min_containers=min_containers,
            max_containers=max_containers,
            text_log_generation_enabled=text_log_generation_enabled,
            min_text_logs=min_text_logs,
            max_text_logs=max_text_logs,
            min_items=min_items,
            max_items=max_items,
            cover_source_manifest=cover_source_manifest,
            cover_source_adventure_name=cover_source_adventure_name,
            cover_similarity_percent=cover_similarity_percent,
            allow_reuse_source_assets=allow_reuse_source_assets,
        )
        if blueprint:
            user_prompt += blueprint.prompt_section(generation_strictness)

        adventure = await db.get(AdventureTemplate, template_id)
        if adventure:
            adventure.generation_logs = []  # type: ignore[assignment]
            await db.commit()
            await _publish_generation_status_with_callback(
                db, adventure, "Analyzing Story Idea...", status_callback=status_callback
            )
            log_structured_event(
                "adventure.generation.status",
                template_id=template_id,
                status=adventure.creation_status,
                phase="analysis",
            )
            await db.commit()

        manifesto: WorldManifesto = await llm.aexecute_complex_task(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=WorldManifesto,
            model=model,
            adventure_id=template_id,
            operation="generate_world",
            phase="analysis",
            metadata={
                "generate_scene_images": generate_scene_images,
                "generate_npc_images": generate_npc_images,
                "generate_item_images": generate_item_images,
                "automatic_npc_voice_assignment": automatic_npc_voice_assignment,
                "min_scenes": min_scenes,
                "max_scenes": max_scenes,
                "min_items": min_items,
                "max_items": max_items,
                "container_generation_enabled": container_generation_enabled,
                "scripts_generation_enabled": scripts_generation_enabled,
                "min_containers": min_containers,
                "max_containers": max_containers,
                "text_log_generation_enabled": text_log_generation_enabled,
                "min_text_logs": min_text_logs,
                "max_text_logs": max_text_logs,
                "quest_generation_enabled": quest_generation_enabled,
                "min_quests": min_quests,
                "max_quests": max_quests,
            },
        )

        manifest_dict = manifesto.model_dump()
        WorldGenerator.preprocess_manifest_object_ids(manifest_dict)
        if blueprint:
            _apply_blueprint_to_manifest(template_id, manifest_dict, blueprint.blueprint)

        log_structured_event(
            "adventure.generation.manifest_received",
            template_id=template_id,
            scene_count=len(manifesto.scenes),
            exit_count=len(manifesto.exits),
            npc_count=len(manifesto.npcs),
            object_count=len(manifesto.objects),
        )

        await _update_generated_adventure_narrative(
            db, template_id, manifest_dict, original_prompt, language, status_callback
        )

        cover_source_assets = None
        if allow_reuse_source_assets and cover_source_adventure_id:
            cover_source_assets = await _load_cover_source_assets(db, cover_source_adventure_id)

        if not scripts_generation_enabled:
            manifest_dict["scripts"] = []
        normalize_new_award_keys(manifest_dict.get("awards"))
        _switch_clock_on_where_needed(manifest_dict)

        objects = manifest_dict.get("objects") or []
        _postprocess_containers(objects, container_generation_enabled, max_containers)
        _postprocess_readable_logs(objects, text_log_generation_enabled, max_text_logs)

        manifest_dict["cover_source_adventure_id"] = cover_source_adventure_id
        manifest_dict["cover_source_adventure_name"] = cover_source_adventure_name
        manifest_dict["cover_similarity_percent"] = max(
            0, min(100, int(cover_similarity_percent or 0))
        )
        manifest_dict["allow_reuse_source_assets"] = bool(allow_reuse_source_assets)
        manifest_dict["scripts_generation_enabled"] = bool(scripts_generation_enabled)

        await apply_manifest(
            db,
            template_id,
            manifest_dict,
            user=user
            if (generate_npc_images or generate_item_images or generate_scene_images)
            else None,
            gen_npc=generate_npc_images,
            gen_items=generate_item_images,
            gen_scenes=generate_scene_images,
            gen_protagonist_image=generate_scene_images,
            selected_image_styles=selected_image_styles,
            source_assets=cover_source_assets,
            status_callback=status_callback,
        )
        await _store_missing_premise(db, template_id, user)

        log_structured_event(
            "adventure.generation.world_applied",
            template_id=template_id,
            scene_count=len(manifesto.scenes),
            exit_count=len(manifesto.exits),
            npc_count=len(manifesto.npcs),
            object_count=len(manifesto.objects),
        )
        await db.flush()

    @staticmethod
    async def apply_manifest(
        db: AsyncSession,
        template_id: str,
        manifest_dict: dict,
        user: Optional[User] = None,
        gen_npc: bool = False,
        gen_items: bool = False,
        gen_scenes: bool = False,
        gen_protagonist_image: bool = False,
        existing_images: Optional[dict] = None,
        source_assets: Optional[dict[str, Any]] = None,
        selected_image_styles: Optional[list[str]] = None,
        status_callback: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> None:
        """Populate (or re-populate) world entities based on a manifest dictionary.

        Delegates to ``world_manifest_applier.apply_manifest``.
        """
        from backend.engine.world.world_manifest_applier import apply_manifest  # noqa: PLC0415

        await apply_manifest(
            db=db,
            template_id=template_id,
            manifest_dict=manifest_dict,
            user=user,
            gen_npc=gen_npc,
            gen_items=gen_items,
            gen_scenes=gen_scenes,
            gen_protagonist_image=gen_protagonist_image,
            existing_images=existing_images,
            source_assets=source_assets,
            selected_image_styles=selected_image_styles,
            status_callback=status_callback,
        )


# Convenience alias so module-level attribute access (world_generator.WorldManifesto etc.) works.
preprocess_manifest_object_ids = WorldGenerator.preprocess_manifest_object_ids
