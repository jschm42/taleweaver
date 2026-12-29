"""Session-scoped materialization and runtime flow for Dynamic Scenes."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.core.content_rules import adventure_content_rules
from backend.engine.turn.turn_transaction import release_write_lock
from backend.engine.world.dynamic_challenge_helper import (
    apply_cluster_key_and_climax_progression,
    apply_dynamic_scripts_and_locks,
    build_dynamic_npc_clones,
    compute_party_hp_budget,
    link_dynamic_npc_inventories,
    resolve_fallback_zone_key_prompt,
    scale_dynamic_object_stats,
)
from backend.engine.world.dynamic_cluster_context import (
    collect_cluster_context,
    link_generated_container_inventories,
    normalize_match_token,
)
from backend.engine.world.dynamic_cluster_graph import (
    ensure_cluster_blueprint,
    persist_cluster_graph_from_entry,
)
from backend.engine.world.dynamic_required_entities import npcs_to_persist, objects_to_persist
from backend.engine.world.dynamic_scene_generator import (
    generate_dynamic_interlude_quote,
    generate_dynamic_scene_payload,
)
from backend.engine.world.dynamic_scene_materialize import (
    _DYNAMIC_ZONE_META_KEY,
    _build_npc_entity,
    _build_object_entity,
    _find_session_scene,
    _safe_slug,
    finish_interlude_task,
    is_unmaterialized_dynamic_scene,
    materialize_existing_dynamic_scene,
    start_interlude_task,
)
from backend.engine.world.dynamic_scene_media import (
    PendingDynamicVisuals,
    extract_tone_text,
    inherited_scene_variants,
    prepare_scene_audio_and_visuals,
    register_pending_dynamic_visuals,
    sync_dynamic_scene_audio,
)
from backend.engine.world.dynamic_scene_schemas import (
    DynamicGeneratedScenePayload,
    normalize_dynamic_generation,
    normalize_dynamic_zone,
)
from backend.engine.world.dynamic_teleport import apply_script_teleport
from backend.models.adventure_template import AdventureTemplate
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

logger = logging.getLogger(__name__)


async def _persist_generated_scene_entities(
    *,
    db: AsyncSession,
    state: SessionState,
    world_exit: WorldExit,
    origin_scene: Optional[WorldScene],
    target_id: str,
    zone: dict[str, Any],
    payload: DynamicGeneratedScenePayload,
    scene_image: Optional[str],
    npc_images: dict[int, Optional[str]],
    object_images: Optional[dict[int, Optional[str]]] = None,
    scene_audio_track_id: Optional[str],
    dyn_cfg: Optional[dict[str, Any]] = None,
    user: Any = None,
    adventure: Any = None,
    visuals_task: Optional[
        asyncio.Task[tuple[Optional[str], dict[int, Optional[str]], dict[int, Optional[str]]]]
    ] = None,
    pending_visuals: Optional[list[PendingDynamicVisuals]] = None,
) -> tuple[WorldScene, dict[str, Any]]:
    materialized_zone = {**zone, "materialized": True}
    new_scene = WorldScene(
        id=target_id,
        template_id=None,
        session_id=state.session_id,
        label=payload.name[:100],
        description=payload.description[:2000],
        image_url=scene_image,
        image_variants=inherited_scene_variants(scene_image, origin_scene),
        audio_track_id=scene_audio_track_id,
        dynamic_zone=materialized_zone,
    )
    db.add(new_scene)

    if (
        str(world_exit.exit_type or "").lower() not in {"bidirectional", "one_way_no_return"}
        and origin_scene
    ):
        db.add(
            WorldExit(
                template_id=None,
                session_id=state.session_id,
                from_scene_id=target_id,
                to_scene_id=origin_scene.id,
                label=f"Return to {origin_scene.label}"[:100],
                exit_type="one_way",
                is_locked=False,
                is_revealed=True,
            )
        )

    spawned_forward_exits = await persist_cluster_graph_from_entry(
        db=db,
        state=state,
        target_id=target_id,
        zone=zone,
        payload=payload,
    )

    spawned_npcs: list[dict[str, Any]] = []
    npc_entries: list[tuple[Any, WorldEntity, bool]] = []
    npc_idx_by_id: dict[str, int] = {}
    party_hp = await compute_party_hp_budget(db, state)
    danger = str(zone.get("danger_level") or "medium")
    max_npcs = max(0, int(zone.get("max_npcs", 2)))
    for idx, npc in enumerate(npcs_to_persist(payload, max_npcs)):
        for npc_entity, is_primary in build_dynamic_npc_clones(
            session_id=state.session_id,
            target_id=target_id,
            npc=npc,
            image_url=npc_images.get(idx),
            state=state,
            party_hp=party_hp,
            danger=danger,
        ):
            db.add(npc_entity)
            npc_idx_by_id[npc_entity.id] = idx
            npc_entries.append((npc, npc_entity, is_primary))
            spawned_npcs.append(
                {
                    "id": npc_entity.id,
                    "name": npc_entity.name,
                    "npc_type": npc_entity.npc_type,
                    "role": npc.role,
                    "attitude": npc.attitude,
                    "combat_role": npc.combat_role,
                    "description": npc_entity.description,
                }
            )

    spawned_objects: list[dict[str, Any]] = []
    persisted_objects = objects_to_persist(payload)
    object_entities: list[WorldEntity] = []
    object_idx_by_id: dict[str, int] = {}
    raw_id_to_entity: dict[str, WorldEntity] = {}
    enemy_hps = [int(ent.max_hp or ent.hp or 0) for _, ent, _ in npc_entries if ent.is_attackable]
    is_climax = int(zone.get("depth") or 1) >= int(zone.get("max_depth") or 3) and bool(
        zone.get("cul_de_sac_on_max_depth", True)
    )
    for idx, obj in enumerate(persisted_objects):
        scale_dynamic_object_stats(
            obj,
            party_hp=party_hp,
            enemy_hps=enemy_hps,
            danger=danger,
            is_climax=is_climax,
            instructions=str(zone.get("instructions") or ""),
        )
        obj_entity = _build_object_entity(
            session_id=state.session_id,
            target_id=target_id,
            obj=obj,
            image_url=(object_images or {}).get(idx),
        )
        db.add(obj_entity)
        object_idx_by_id[obj_entity.id] = idx
        object_entities.append(obj_entity)
        raw_id_to_entity[normalize_match_token(obj.id)] = obj_entity
        raw_id_to_entity.setdefault(normalize_match_token(obj.name), obj_entity)
        spawned_objects.append(
            {
                "id": obj_entity.id,
                "name": obj_entity.name,
                "item_type": obj_entity.item_type,
                "is_takeable": obj_entity.is_portable,
                "description": obj_entity.description,
                "hp_change": obj.hp_change,
                "stamina_change": obj.stamina_change,
                "mana_change": obj.mana_change,
                "damage_dice": obj.damage_dice,
            }
        )
    link_generated_container_inventories(persisted_objects, raw_id_to_entity)
    link_dynamic_npc_inventories(npc_entries, raw_id_to_entity)
    apply_dynamic_scripts_and_locks(persisted_objects, npc_entries, raw_id_to_entity)
    zone_key_entity = await apply_cluster_key_and_climax_progression(
        db=db,
        state=state,
        zone=zone,
        target_id=target_id,
        npc_entities=[ent for _, ent, _ in npc_entries],
        object_entities=object_entities,
        dyn_cfg=dyn_cfg,
        user=user,
        adventure=adventure,
        pregenerated_key_image=(object_images or {}).get(-1),
        key_image_pregenerated=True,
    )
    register_pending_dynamic_visuals(
        pending_visuals,
        scene_id=target_id,
        npc_idx_by_id=npc_idx_by_id,
        object_idx_by_id=object_idx_by_id,
        zone_key_entity=zone_key_entity,
        visuals_task=visuals_task,
    )

    entity_states = dict(state.entity_states or {})
    dyn_meta = dict(entity_states.get(_DYNAMIC_ZONE_META_KEY) or {})
    dyn_meta[target_id] = materialized_zone
    entity_states[_DYNAMIC_ZONE_META_KEY] = dyn_meta
    state.entity_states = entity_states
    flag_modified(state, "entity_states")

    generated_scene_data = {
        "id": target_id,
        "origin_scene_id": origin_scene.id if origin_scene else world_exit.from_scene_id,
        "zone_id": zone["zone_id"],
        "theme": zone["theme"],
        "depth": int(zone.get("depth") or 1),
        "max_depth": int(zone.get("max_depth") or 3),
        "danger_level": str(zone.get("danger_level") or "medium"),
        "name": new_scene.label,
        "description": new_scene.description,
        "visual_description": payload.visual_description,
        "music_prompt": payload.music_prompt,
        "npcs": spawned_npcs,
        "objects": spawned_objects,
        "forward_exits": spawned_forward_exits,
    }
    return new_scene, generated_scene_data


async def _generate_new_scene_payload(
    *,
    db: AsyncSession,
    state: SessionState,
    adventure: AdventureTemplate,
    user: Any,
    world_exit: WorldExit,
    origin_scene: Optional[WorldScene],
    target_id: str,
    zone: dict[str, Any],
    dyn_cfg: dict[str, Any],
    language: str,
    tone_text: str,
    cluster_context: Optional[list[dict[str, Any]]],
    emit_sse: Optional[Callable[[str, dict[str, Any]], Awaitable[None]]],
) -> DynamicGeneratedScenePayload:
    origin_name = origin_scene.label if origin_scene else world_exit.from_scene_id
    origin_desc = origin_scene.description if origin_scene else ""
    adv_title = adventure.title or "Adventure"
    adv_setting = adventure.plot or adventure.teaser or ""
    effective_lang = language or adventure.language or "English"
    exit_label = world_exit.label or "Passage"

    # Generation takes many model calls: nobody else's write may wait for it.
    await release_write_lock(db, state)
    interlude_task = await start_interlude_task(
        dyn_cfg=dyn_cfg,
        emit_sse=emit_sse,
        db=db,
        state=state,
        adventure=adventure,
        user=user,
        origin_name=origin_name,
        tone_text=tone_text,
        zone=zone,
        language=effective_lang,
        world_exit=world_exit,
        interlude_fn=generate_dynamic_interlude_quote,
    )
    try:
        if int(zone.get("depth") or 1) == 1:
            await ensure_cluster_blueprint(
                state=state,
                target_id=target_id,
                zone=zone,
                adventure_title=adv_title,
                adventure_setting=adv_setting,
                adventure_tone=tone_text,
                origin_scene_name=origin_name,
                origin_scene_description=origin_desc,
                exit_label=exit_label,
                user=user,
                adventure_id=adventure.id,
                game_id=state.session_id,
                language=effective_lang,
                generation_config=dyn_cfg,
            )

        payload = await asyncio.create_task(
            generate_dynamic_scene_payload(
                adventure_title=adv_title,
                adventure_setting=adv_setting,
                adventure_tone=tone_text,
                origin_scene_name=origin_name,
                origin_scene_description=origin_desc,
                exit_label=exit_label,
                dynamic_zone=zone,
                user=user,
                db=db,
                adventure_id=adventure.id,
                game_id=state.session_id,
                language=effective_lang,
                max_npcs_default=int(dyn_cfg.get("max_npcs", 2)),
                generation_config=dyn_cfg,
                cluster_context=cluster_context,
                content_rules=adventure_content_rules(adventure),
            )
        )
    except Exception:
        if interlude_task and not interlude_task.done():
            interlude_task.cancel()
        raise
    await finish_interlude_task(interlude_task)
    return payload


async def materialize_dynamic_scene_for_exit(
    *,
    db: AsyncSession,
    state: SessionState,
    adventure: AdventureTemplate,
    user: Any,
    world_exit: WorldExit,
    origin_scene: Optional[WorldScene],
    language: str = "English",
    emit_sse: Optional[Callable[[str, dict[str, Any]], Awaitable[None]]] = None,
    pending_visuals: Optional[list[PendingDynamicVisuals]] = None,
) -> WorldScene:
    """Create a persistent session WorldScene, exits, and entities on first dynamic exit entry."""
    target_id = (
        world_exit.to_scene_id
        if not origin_scene or world_exit.from_scene_id.lower() == origin_scene.id.lower()
        else world_exit.from_scene_id
    )
    existing = await _find_session_scene(db, state.session_id, target_id)
    if existing:
        if is_unmaterialized_dynamic_scene(state, existing):
            return (
                await materialize_existing_dynamic_scene(
                    db=db,
                    state=state,
                    adventure=adventure,
                    user=user,
                    target_scene=existing,
                    origin_scene=origin_scene,
                    exit_label=world_exit.label or "Passage",
                    language=language,
                    emit_sse=emit_sse,
                    payload_fn=generate_dynamic_scene_payload,
                    interlude_fn=generate_dynamic_interlude_quote,
                    pending_visuals=pending_visuals,
                )
                or existing
            )
        sync_dynamic_scene_audio(state, existing.id)
        return existing

    zone = normalize_dynamic_zone(world_exit.dynamic_zone)
    if not zone:
        raise ValueError(f"Exit '{world_exit.id}' is not a valid dynamic exit.")

    dyn_cfg = normalize_dynamic_generation(getattr(adventure, "dynamic_generation", None))
    raw_zone = world_exit.dynamic_zone if isinstance(world_exit.dynamic_zone, dict) else {}
    max_npcs = max(
        0,
        int(
            zone["max_npcs"] if raw_zone.get("max_npcs") is not None else dyn_cfg.get("max_npcs", 2)
        ),
    )
    zone["max_npcs"] = max_npcs
    if emit_sse:
        await emit_sse("status", {"content": "Exploring uncharted territory..."})

    tone_text = extract_tone_text(adventure, user)
    cluster_context = (
        await collect_cluster_context(db, state, zone["zone_id"], exclude_scene_id=target_id)
        if zone.get("cluster_consistency", True)
        else None
    )
    payload = await _generate_new_scene_payload(
        db=db,
        state=state,
        adventure=adventure,
        user=user,
        world_exit=world_exit,
        origin_scene=origin_scene,
        target_id=target_id,
        zone=zone,
        dyn_cfg=dyn_cfg,
        language=language,
        tone_text=tone_text,
        cluster_context=cluster_context,
        emit_sse=emit_sse,
    )

    zone_key_prompt_args = await resolve_fallback_zone_key_prompt(
        db=db,
        session_id=state.session_id,
        zone=zone,
        payload=payload,
        max_npcs=max_npcs,
        adventure=adventure,
        user=user,
    )
    (
        scene_image,
        npc_images,
        object_images,
        scene_audio_track_id,
        visuals_task,
    ) = await prepare_scene_audio_and_visuals(
        db=db,
        state=state,
        dyn_cfg=dyn_cfg,
        origin_scene=origin_scene,
        target_id=target_id,
        zone=zone,
        payload=payload,
        adventure=adventure,
        user=user,
        max_npcs=max_npcs,
        zone_key_prompt_args=zone_key_prompt_args,
        defer_visuals=pending_visuals is not None,
    )
    try:
        new_scene, generated_scene_data = await _persist_generated_scene_entities(
            db=db,
            state=state,
            world_exit=world_exit,
            origin_scene=origin_scene,
            target_id=target_id,
            zone=zone,
            payload=payload,
            scene_image=scene_image,
            npc_images=npc_images,
            object_images=object_images,
            scene_audio_track_id=scene_audio_track_id,
            dyn_cfg=dyn_cfg,
            user=user,
            adventure=adventure,
            visuals_task=visuals_task,
            pending_visuals=pending_visuals,
        )
        await db.flush()
    except Exception:
        if visuals_task and not visuals_task.done():
            visuals_task.cancel()
        raise

    after_script = str(zone.get("on_after_generated_script") or "").strip()
    if after_script:
        from backend.engine.interaction.trigger_service import TriggerService

        await TriggerService.execute_trigger(
            db,
            state,
            "after_generated",
            target_id,
            script_code=after_script,
            extra_scope={"generated_scene": generated_scene_data},
        )
        await db.flush()

    return new_scene


async def prepare_dynamic_traversal_sse(
    *,
    interactions: Any,
    exit_ref: str,
    language: Optional[str] = None,
) -> AsyncGenerator[str]:
    """Stream interlude quote and materialize a dynamic exit or scene before traversal."""
    state: SessionState = interactions.state
    db: AsyncSession = interactions.db
    world_exit = await interactions._resolve_traversal_exit(exit_ref)
    if not world_exit or world_exit.is_locked:
        return

    current_scene_id = str(state.current_scene_id or "").strip()
    if world_exit.from_scene_id.lower() == current_scene_id.lower():
        target_id = world_exit.to_scene_id
    elif (
        str(world_exit.exit_type or "").lower() == "bidirectional"
        and world_exit.to_scene_id.lower() == current_scene_id.lower()
    ):
        target_id = world_exit.from_scene_id
    else:
        return

    target_scene = await _find_session_scene(db, state.session_id, target_id)
    target_is_unmaterialized = is_unmaterialized_dynamic_scene(state, target_scene)
    if not world_exit.dynamic_zone and not target_is_unmaterialized:
        return

    if target_scene and not target_is_unmaterialized:
        sync_dynamic_scene_audio(state, target_id)
        return

    origin_scene = await _find_session_scene(db, state.session_id, current_scene_id)
    queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

    async def emit_sse(event_name: str, data: dict[str, Any]) -> None:
        await queue.put(f"event: {event_name}\ndata: {json.dumps(data)}\n\n")

    async def _worker() -> None:
        try:
            await materialize_dynamic_scene_for_exit(
                db=db,
                state=state,
                adventure=interactions.adventure,
                user=interactions.manager.user,
                world_exit=world_exit,
                origin_scene=origin_scene,
                language=language or interactions.adventure.language or "English",
                emit_sse=emit_sse,
                pending_visuals=getattr(interactions.manager, "pending_dynamic_visuals", None),
            )
            await db.commit()
        finally:
            await queue.put(None)

    task = asyncio.create_task(_worker())
    try:
        while True:
            chunk = await queue.get()
            if chunk is None:
                break
            yield chunk
    finally:
        # A client disconnect closes this generator mid-stream; still let the paid generation
        # finish and commit on this session instead of leaving an orphaned task behind.
        await asyncio.shield(task)


__all__ = [
    "_build_npc_entity",
    "_build_object_entity",
    "_find_session_scene",
    "_safe_slug",
    "apply_script_teleport",
    "is_unmaterialized_dynamic_scene",
    "materialize_dynamic_scene_for_exit",
    "materialize_existing_dynamic_scene",
    "prepare_dynamic_traversal_sse",
    "sync_dynamic_scene_audio",
]
