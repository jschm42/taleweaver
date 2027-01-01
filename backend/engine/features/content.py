"""Which feature modules have content in an adventure (the input of ``auto``).

The same check runs for the turn (on the loaded world) and for the editor (on the stored
template), so both show the same switch states.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.features.catalog import FEATURE_MODULES, FeatureContent
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene


def content_flags(
    adventure: Mapping[str, Any],
    scenes: Iterable[Mapping[str, Any]],
    npcs: Iterable[Mapping[str, Any]],
    exits: Iterable[Mapping[str, Any]] = (),
    objects: Iterable[Mapping[str, Any]] = (),
) -> dict[str, bool]:
    """``{feature_id: has content}`` for every catalog module, from plain dicts."""
    content = FeatureContent(
        adventure=adventure,
        scenes=list(scenes),
        npcs=list(npcs),
        exits=list(exits),
        objects=list(objects),
    )
    return {module.id: module.has_content(content) for module in FEATURE_MODULES}


def flags_from_models(
    adventure: Any, scenes: Iterable[Any], entities: Iterable[Any], exits: Iterable[Any] = ()
) -> dict[str, bool]:
    """The same check on ORM rows of one adventure (template or loaded session world)."""
    adventure_view: dict[str, Any] = {
        "cutscenes": getattr(adventure, "cutscenes", None),
        "audio_tracks": getattr(adventure, "audio_tracks", None),
        "npc_conversations": getattr(adventure, "npc_conversations", None),
        "clock_enabled": getattr(adventure, "clock_enabled", False),
        "rule_enforcement_mode": getattr(adventure, "rule_enforcement_mode", None),
    }
    scene_views = [
        {
            "is_fast_travel_point": s.is_fast_travel_point,
            "image_variants": s.image_variants,
            "spawners": s.spawners,
        }
        for s in scenes
    ]
    npc_views = [
        {"metadata_json": e.metadata_json or {}} for e in entities if e.entity_type == "NPC"
    ]
    object_views = [
        {"item_type": e.item_type, "metadata_json": e.metadata_json or {}}
        for e in entities
        if e.entity_type == "OBJECT"
    ]
    exit_views = [{"access": e.access} for e in exits]
    return content_flags(adventure_view, scene_views, npc_views, exit_views, object_views)


async def template_content_flags(db: AsyncSession, adventure: Any) -> dict[str, bool]:
    """Content flags of a stored adventure template (its own world, no session rows)."""
    scenes = (
        (
            await db.execute(
                select(WorldScene).where(
                    WorldScene.template_id == adventure.id, WorldScene.session_id.is_(None)
                )
            )
        )
        .scalars()
        .all()
    )
    entities = (
        (
            await db.execute(
                select(WorldEntity).where(
                    WorldEntity.template_id == adventure.id,
                    WorldEntity.session_id.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    exits = (
        (
            await db.execute(
                select(WorldExit).where(
                    WorldExit.template_id == adventure.id, WorldExit.session_id.is_(None)
                )
            )
        )
        .scalars()
        .all()
    )
    return flags_from_models(adventure, scenes, entities, exits)
