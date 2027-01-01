"""Scene and exit persistence."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.audio.audio_library import track_id_or_none
from backend.engine.checks.authored import normalize_checks
from backend.engine.manifest_apply.assets import needs_image
from backend.engine.manifest_apply.context import ApplyContext, generator_module
from backend.engine.manifest_apply.visuals import (
    generate_image,
    pick_existing_image,
    placeholder_image,
    t2i_config,
)
from backend.engine.media.image_prompt_context import build_scene_image_prompt
from backend.engine.rules.exit_access import normalize_access
from backend.engine.rules.fast_travel import normalize_unlock_mode
from backend.engine.rules.scene_image_variants import map_variants
from backend.engine.rules.spawners import normalize_spawners
from backend.engine.rules.travel_time import normalize_travel_label, normalize_travel_ticks
from backend.engine.world.dynamic_scene_schemas import normalize_dynamic_zone
from backend.engine.world.scene_fields import SCENE_SCRIPT_FIELDS
from backend.engine.world.sections import scene_section_id, section_id_or_none
from backend.models.world_entity import WorldExit, WorldScene

MAX_DECORATIVE_OBJECTS = 7
MAX_DECORATIVE_LENGTH = 100
_EXIT_SCRIPT_FIELDS = (
    "unlock_expression",
    "on_open_exit_script",
    "on_open_exit_text",
    "on_exit_used_script",
    "on_exit_used_text",
    "on_unlock_success_script",
    "on_unlock_success_text",
    "on_unlock_failure_script",
    "on_unlock_failure_text",
)


def clean_decorative_objects(decorative: Any) -> list[str]:
    if not isinstance(decorative, list):
        return []
    cleaned = [
        d.strip()[:MAX_DECORATIVE_LENGTH] for d in decorative if isinstance(d, str) and d.strip()
    ]
    return cleaned[:MAX_DECORATIVE_OBJECTS]


def _scene_prompt(scene: dict[str, Any]) -> str:
    zone = scene.get("dynamic_zone") if isinstance(scene.get("dynamic_zone"), dict) else {}
    desc = str(scene.get("description") or zone.get("theme") or "")
    return build_scene_image_prompt(
        scene["name"],
        desc,
        decorative_objects=clean_decorative_objects(scene.get("decorative_objects")),
    )


async def _scene_image(
    ctx: ApplyContext, scene: dict[str, Any], position: tuple[int, int]
) -> Optional[str]:
    from backend.engine.media.media_engine import MediaEngine

    image_url = await pick_existing_image(
        ctx,
        kind="scene",
        label=f"Scene: {scene.get('name')}",
        source_asset_id=scene.get("source_asset_id"),
        before=[ctx.existing_images.get(scene["id"])],
        after=[scene.get("image_url")],
    )
    if not needs_image(image_url):
        return image_url
    if ctx.user and ctx.gen_scenes:
        prompt = _scene_prompt(scene)
        user_config, api_keys = t2i_config(ctx)
        idx, total = position
        image_url = await generate_image(
            ctx,
            status=f"Envisioning Scene {idx}/{total}: {scene['name']}...",
            prompt=prompt,
            factory=lambda: MediaEngine.generate_scene_image(
                prompt,
                ctx.template_id,
                user_config,
                api_keys,
                style_instruction=ctx.style_instruction,
            ),
            timeout=generator_module()._image_generation_timeout_seconds(),
            failure_label=f"Scene image generation for {ctx.template_id}/{scene['id']}",
        )
    if not needs_image(image_url):
        return image_url
    return await placeholder_image(ctx, scene["id"], category="SCENE", subdir="scenes")


def _scene_variants(ctx: ApplyContext, scene: dict[str, Any]) -> Optional[dict[str, str]]:
    """The manifest's dawn/dusk/night images, else those the scene had before."""
    own = map_variants(scene.get("image_variants"), lambda url: None if needs_image(url) else url)
    return own or ctx.existing_variants.get(scene["id"])


def _section_of(ctx: ApplyContext, scene: dict[str, Any]) -> Any:
    """The scene's region: its own built section, else the first built one. A manifest without
    a section list (a merged region) keeps the scene's own section. The manifest entry gets the
    result too, so the stored manifest matches the rows."""
    sections = ctx.manifest.get("sections")
    if not sections:
        return section_id_or_none(scene.get("section_id"))
    scene["section_id"] = scene_section_id(sections, scene.get("section_id"))
    return scene["section_id"]


async def persist_scenes(ctx: ApplyContext, scenes: list[dict[str, Any]]) -> None:
    filtered_scenes = [
        scene
        for scene in scenes
        if not str(scene.get("id") or "").strip().upper().startswith("DYN_")
    ]
    total = len(filtered_scenes)
    for idx, scene in enumerate(filtered_scenes, start=1):
        if scene["id"] in ctx.seen_scene_ids:
            continue
        ctx.seen_scene_ids.add(scene["id"])
        image_url = await _scene_image(ctx, scene, (idx, total))
        raw_zone = scene.get("dynamic_zone")
        norm_zone = normalize_dynamic_zone(raw_zone) if isinstance(raw_zone, dict) else None
        description = str(scene.get("description") or (norm_zone or {}).get("theme") or "")
        ctx.db.add(
            WorldScene(
                id=scene["id"],
                template_id=ctx.template_id,
                label=scene.get("name") or scene.get("label") or "Unknown Scene",
                description=description,
                image_url=image_url,
                image_variants=_scene_variants(ctx, scene),
                checks=normalize_checks(scene.get("checks")),
                spawners=normalize_spawners(scene.get("spawners")),
                decorative_objects=clean_decorative_objects(scene.get("decorative_objects"))
                or None,
                dynamic_zone=norm_zone,
                **{key: scene.get(key) or None for key in SCENE_SCRIPT_FIELDS},
                audio_track_id=track_id_or_none(
                    scene.get("audio_track_id") or scene.get("music_track_id")
                ),
                is_respawn_point=scene.get("is_respawn_point") is True,
                section_id=_section_of(ctx, scene),
                is_fast_travel_point=scene.get("is_fast_travel_point") is True,
                fast_travel_unlock=normalize_unlock_mode(scene.get("fast_travel_unlock")),
            )
        )


def _is_bidirectional(exit_def: dict[str, Any]) -> bool:
    exit_type = str(exit_def.get("exit_type") or "").strip().lower()
    if exit_type in ("bidirectional", "one_way"):
        return exit_type == "bidirectional"
    return bool(exit_def.get("is_bidirectional", True))


def persist_exits(db: AsyncSession, template_id: str, exits: list[dict[str, Any]]) -> None:
    """Adds exits, skipping duplicates (a bidirectional pair counts once in either direction)."""
    normalize_unlock = generator_module()._normalize_unlock_requirements
    seen: set[tuple[str, ...]] = set()
    for exit_def in exits:
        from_id = exit_def["from_scene_id"]
        to_id = exit_def["to_scene_id"]
        bidirectional = _is_bidirectional(exit_def)
        key = ("pair", *sorted((from_id, to_id))) if bidirectional else ("directed", from_id, to_id)
        if key in seen:
            continue
        seen.add(key)
        code_to_unlock, item_to_unlock, rule_to_unlock = normalize_unlock(
            exit_def.get("code_to_unlock"),
            exit_def.get("item_to_unlock"),
            exit_def.get("rule_to_unlock"),
        )
        db.add(
            WorldExit(
                template_id=template_id,
                from_scene_id=from_id,
                to_scene_id=to_id,
                label=str(exit_def.get("label") or "").strip(),
                exit_type="bidirectional" if bidirectional else "one_way",
                is_locked=bool(exit_def.get("is_locked", False)),
                is_revealed=bool(exit_def.get("is_revealed", False)),
                companions_allowed=exit_def.get("companions_allowed") is not False,
                travel_minutes=normalize_travel_ticks(
                    exit_def.get("travel_ticks")
                    if exit_def.get("travel_ticks") is not None
                    else exit_def.get("travel_minutes")
                ),
                travel_label=normalize_travel_label(exit_def.get("travel_label")),
                access=normalize_access(exit_def.get("access")),
                checks=normalize_checks(exit_def.get("checks")),
                lock_description=exit_def.get("lock_description"),
                code_to_unlock=code_to_unlock,
                item_to_unlock=item_to_unlock,
                rule_to_unlock=rule_to_unlock,
                dynamic_zone=normalize_dynamic_zone(exit_def.get("dynamic_zone")),
                **{field: exit_def.get(field) or None for field in _EXIT_SCRIPT_FIELDS},
            )
        )
