import logging
from typing import Any, Optional

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.engine.attitudes.core import mark_attitudes
from backend.engine.audio.voice_casting import PROTAGONIST_VOICE_KEY, cast_adventure_voices
from backend.engine.checks.authored import CHECKS_FIELD, RED_LINES_FIELD
from backend.engine.interaction.map_engine import MapEngine
from backend.engine.party.party_view import mark_active_companion, mark_recruitable_npcs
from backend.engine.rules.container_contents import contained_item_ids
from backend.engine.rules.game_clock import get_elapsed_ticks
from backend.engine.rules.item_stacks import stack_view
from backend.engine.rules.quest_items import mark_scene_quest_items
from backend.engine.rules.resting import mark_time_skips
from backend.engine.rules.status_effect_presenter import enrich_status_effects_for_ui
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.sessions.active_sequence import progression_mode, shown_sequence
from backend.engine.sessions.asset_url_healing import (
    heal_template_avatar_profile_image,
    resolve_existing_data_asset_url,
)
from backend.engine.sessions.scene_images import SceneImagePicker, load_scene_image_picker
from backend.engine.sessions.sequence_progress import evaluate_sequence_progress
from backend.engine.sessions.session_adventure import (
    SESSION_MANIFEST_SNAPSHOT_KEY,
    build_session_snapshot,
    extract_snapshot,
)
from backend.engine.sessions.session_start_settings import (
    resolve_initial_scene_id,
    resolve_start_datetime,
)
from backend.engine.sessions.sheet_snapshot import build_sheet_snapshot
from backend.engine.world.dynamic_scene_schemas import normalize_dynamic_zone
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.editor_change import EditorChange
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from backend.models.world_map import WorldMap

logger = logging.getLogger(__name__)


def _entity_override(overrides: dict[str, Any], normalized: dict[str, Any], eid: Any) -> dict:
    """Session override for an entity id (exact match first, then case-insensitive)."""
    if eid in overrides:
        return overrides[eid]
    return normalized.get(str(eid or "").strip().upper()) or {}


def _listed_in_discoveries(ent: dict[str, Any]) -> bool:
    metadata = ent.get("metadata_json") if isinstance(ent.get("metadata_json"), dict) else {}
    visibility = metadata.get("discovery_visibility")
    listed = visibility.get("listed_in_discoveries") if isinstance(visibility, dict) else None
    if isinstance(listed, bool):
        return listed
    return str(ent.get("item_type") or "").upper() != "SWITCH"


def _client_entity(*args: Any) -> dict[str, Any]:
    """The merged entity without the author's dice checks: they hold secrets."""
    entity = _merge_session_entity(*args)
    metadata = entity.get("metadata_json")
    stack = stack_view(entity, {str(entity.get("id")): entity})
    if stack is not None:
        entity["stack"] = stack
    if isinstance(metadata, dict):
        hidden = (CHECKS_FIELD, RED_LINES_FIELD)
        entity["metadata_json"] = {k: v for k, v in metadata.items() if k not in hidden}
    return entity


def _merge_session_entity(
    ent: dict[str, Any], overrides: dict[str, Any], normalized: dict[str, Any]
) -> dict[str, Any]:
    override = _entity_override(overrides, normalized, ent.get("id"))
    ent.update(override)
    metadata = ent.get("metadata_json") if isinstance(ent.get("metadata_json"), dict) else {}
    if "locked" not in ent and isinstance(metadata.get("locked"), bool):
        ent["locked"] = metadata["locked"]
    elif isinstance(ent.get("locked"), bool) and isinstance(ent.get("metadata_json"), dict):
        metadata = {**metadata, "locked": ent["locked"]}
        ent["metadata_json"] = metadata
    if isinstance(ent.get("disabled_switch_states"), list) and isinstance(
        metadata.get("switch"), dict
    ):
        metadata = {
            **metadata,
            "switch": {**metadata["switch"], "disabled_states": ent["disabled_switch_states"]},
            "switch_disabled_states": ent["disabled_switch_states"],
        }
        ent["metadata_json"] = metadata
    elif "disabled_switch_states" not in ent:
        sw_cfg = metadata.get("switch") if isinstance(metadata.get("switch"), dict) else {}
        cfg_disabled = sw_cfg.get("disabled_states") or metadata.get("switch_disabled_states")
        if isinstance(cfg_disabled, list):
            ent["disabled_switch_states"] = cfg_disabled
    if "switch_status_text" in ent and isinstance(metadata.get("switch"), dict):
        metadata = {
            **metadata,
            "switch": {
                **metadata["switch"],
                "status_text": str(ent.get("switch_status_text") or ""),
            },
            "switch_status_text": str(ent.get("switch_status_text") or ""),
        }
        ent["metadata_json"] = metadata
    elif "switch_status_text" not in ent:
        sw_cfg = metadata.get("switch") if isinstance(metadata.get("switch"), dict) else {}
        cfg_status = sw_cfg.get("status_text") or metadata.get("switch_status_text")
        if cfg_status is not None:
            ent["switch_status_text"] = str(cfg_status)
    # CONSTRUCTABLE recipes are meta items and never appear in the world.
    if str(ent.get("item_type") or "").upper() == "CONSTRUCTABLE":
        ent["is_hidden"] = True
    ent["listed_in_discoveries"] = _listed_in_discoveries(ent)
    ent["image_url"] = resolve_existing_data_asset_url(ent.get("image_url"))
    return ent


def _normalized_scene_id(scene_id: Any) -> str:
    return str(scene_id or "").strip().lower().replace("-", "_").replace(" ", "_")


def _visible_in_scene(ent: dict[str, Any], scene_key: str, contained_ids: set[str]) -> bool:
    return (
        _normalized_scene_id(ent.get("current_scene_id")) == scene_key
        and not ent.get("is_hidden")
        and not ent.get("is_in_inventory")
        and str(ent.get("id") or "") not in contained_ids
    )


class AdventureLogic:
    """Class grouping core business logic and helper functions for Adventure management."""

    SESSION_MANIFEST_SNAPSHOT_KEY = SESSION_MANIFEST_SNAPSHOT_KEY

    @staticmethod
    async def get_or_create_map(
        db: AsyncSession, template_id: Optional[str], session_id: Optional[str] = None
    ) -> WorldMap:
        """Fetch or lazily create a WorldMap row for the given adventure session."""
        if session_id:
            query = select(WorldMap).where(WorldMap.session_id == session_id)
        else:
            query = select(WorldMap).where(
                WorldMap.template_id == template_id, WorldMap.session_id.is_(None)
            )

        result = await db.execute(query)
        world_map = result.scalars().first()

        if not world_map:
            world_map = WorldMap(template_id=template_id, session_id=session_id)
            db.add(world_map)
            await db.flush()
        return world_map

    @staticmethod
    def build_session_manifest_snapshot(adventure: Optional[AdventureTemplate]) -> dict[str, Any]:
        """Full adventure copy that keeps a session independent of its template."""
        return build_session_snapshot(adventure)

    @staticmethod
    def extract_manifest_snapshot(state: Optional[SessionState]) -> dict[str, Any]:
        return extract_snapshot(state)

    @staticmethod
    def resolve_manifest_for_state(state: SessionState) -> dict[str, Any]:
        snapshot = AdventureLogic.extract_manifest_snapshot(state)
        manifest = snapshot.get("original_manifest")
        if isinstance(manifest, dict) and manifest:
            return manifest
        adventure_meta = snapshot.get("adventure")
        if isinstance(adventure_meta, dict):
            return adventure_meta
        return {}

    @staticmethod
    def calculate_quest_progress(quests: list[dict[str, Optional[Any]]]) -> int:
        if not quests:
            return 0
        total = len(quests)
        if total == 0:
            return 0
        completed = len([q for q in quests if q.get("status") == "completed"])
        return int((completed / total) * 100)

    @staticmethod
    def extract_asset_snapshot(state: Optional[SessionState]) -> dict[str, Any]:
        if not state:
            return {}
        raw = state.entity_states or {}
        if not isinstance(raw, dict):
            return {}
        snap = raw.get("__asset_snapshot__")
        return snap if isinstance(snap, dict) else {}

    @staticmethod
    def get_combat_snapshot(state: Optional[SessionState]) -> dict[str, Optional[Any]]:
        if not state:
            return None
        raw = state.entity_states or {}
        if not isinstance(raw, dict):
            return None
        combat = raw.get("__combat__")
        if not isinstance(combat, dict):
            return None
        return combat

    @staticmethod
    def resolve_session_asset(
        state: Optional[SessionState], key: str, fallback: Optional[str] = None
    ) -> Optional[str]:
        if not state:
            return AdventureLogic.resolve_existing_data_asset_url(fallback)
        snapshot = AdventureLogic.extract_asset_snapshot(state)
        value = snapshot.get(key)
        candidate = value if isinstance(value, str) and value else fallback
        return AdventureLogic.resolve_existing_data_asset_url(candidate)

    @staticmethod
    def resolve_existing_data_asset_url(url: Optional[str]) -> Optional[str]:
        """Best-effort repair for stale /data URLs that no longer match current folders."""
        return resolve_existing_data_asset_url(url)

    @staticmethod
    def heal_template_avatar_profile_image(
        template_id: Optional[str], profile_image: Optional[str]
    ) -> Optional[str]:
        """Heals template avatar profile image if it points to a deleted session path."""
        return heal_template_avatar_profile_image(template_id, profile_image)

    @staticmethod
    async def resolve_scene_image(
        db: AsyncSession, state: SessionState, scene_id: str
    ) -> Optional[str]:
        """Resolves the image for a scene: session override, then the session's scene copy.

        A scene with images for other times of the day shows the one that fits the clock.
        """
        # 1. Try session override (e.g. generated image)
        img = AdventureLogic.resolve_existing_data_asset_url(
            AdventureLogic.resolve_session_asset(state, scene_id)
        )
        if img:
            return img

        # 2. The session's own scene copy; the template row only for sessions without copies.
        res = await db.execute(
            select(WorldScene.image_url, WorldScene.image_variants)
            .where(
                WorldScene.id == scene_id,
                or_(
                    WorldScene.session_id == state.session_id,
                    and_(
                        WorldScene.template_id == state.template_id,
                        WorldScene.session_id.is_(None),
                    ),
                ),
            )
            .order_by(WorldScene.session_id.is_(None))
        )
        row = res.first()
        if row is None:
            return None
        picker = await load_scene_image_picker(db, state)
        return AdventureLogic.resolve_existing_data_asset_url(
            picker.url(scene_id, row.image_url, row.image_variants)
        )

    @staticmethod
    def resolve_start_datetime(
        manifest: dict[str, Optional[Any]],
        state: Optional[SessionState] = None,
        time_config: Optional[dict] = None,
    ) -> Optional[str]:
        """Returns a usable ISO datetime string. Prioritizes session-specific state over manifest."""
        return resolve_start_datetime(manifest, state=state, time_config=time_config)

    @staticmethod
    async def resolve_initial_scene_id(db: AsyncSession, template_id: Optional[str]) -> str:
        """Resolve a stable initial scene for a fresh session (see session_start_settings)."""
        return await resolve_initial_scene_id(db, template_id)

    @staticmethod
    def session_owner_id(state: SessionState) -> Optional[str]:
        """Owner of a session: the game session's user (never null), else the state's user."""
        session = state.session
        return (session.user_id if session else None) or state.user_id

    @staticmethod
    async def resolve_session_state(
        db: AsyncSession, session_or_template_id: str, user_id: Optional[str] = None
    ) -> Optional[SessionState]:
        """Resolve a session state by session id first, then by template/adventure id.

        With ``user_id``, only that user's session is returned (None for anyone else's).
        """
        direct_res = await db.execute(
            select(SessionState)
            .options(selectinload(SessionState.session))
            .where(SessionState.session_id == session_or_template_id)
        )
        direct_state = direct_res.scalars().first()
        if direct_state:
            if user_id and AdventureLogic.session_owner_id(direct_state) != user_id:
                return None
            return direct_state

        session_candidate = None
        session_by_id_res = await db.execute(
            select(GameSession).where(GameSession.id == session_or_template_id)
        )
        session_candidate = session_by_id_res.scalars().first()

        if not session_candidate:
            template_session_res = await db.execute(
                select(GameSession)
                .where(GameSession.template_id == session_or_template_id)
                .order_by(GameSession.updated_at.desc())
            )
            template_sessions = template_session_res.scalars().all()
            if user_id:
                session_candidate = next(
                    (s for s in template_sessions if s.user_id == user_id), None
                )
            else:
                session_candidate = template_sessions[0] if template_sessions else None

        if session_candidate:
            if user_id and session_candidate.user_id != user_id:
                return None
            existing_for_candidate_res = await db.execute(
                select(SessionState)
                .options(selectinload(SessionState.session))
                .where(SessionState.session_id == session_candidate.id)
            )
            existing_for_candidate = existing_for_candidate_res.scalars().first()
            if existing_for_candidate:
                return existing_for_candidate

            # Auto-healing logic
            first_scene_id = await AdventureLogic.resolve_initial_scene_id(
                db, session_candidate.template_id
            )

            adv_res = await db.execute(
                select(AdventureTemplate).where(
                    AdventureTemplate.id == session_candidate.template_id
                )
            )
            adventure = adv_res.scalars().first()

            healed_state = SessionState(
                session=session_candidate,
                user_id=session_candidate.user_id,
                template_id=session_candidate.template_id,
                avatar_id=session_candidate.avatar_id,
                current_scene_id=first_scene_id,
                in_game_time=0,
                entity_states={
                    AdventureLogic.SESSION_MANIFEST_SNAPSHOT_KEY: AdventureLogic.build_session_manifest_snapshot(
                        adventure
                    )
                }
                if adventure
                else {},
                quests=adventure.quests if adventure else [],
                plot=adventure.plot if adventure else None,
                rules=adventure.rules if adventure else None,
                completed_condition=adventure.completed_condition if adventure else None,
                gameover_condition=adventure.gameover_condition if adventure else None,
                tts_director_notes=adventure.tts_director_notes if adventure else None,
            )
            db.add(healed_state)
            await db.commit()
            await db.refresh(healed_state, ["session"])
            return healed_state
        return None

    @staticmethod
    async def build_session_entities(db: AsyncSession, state: SessionState) -> list[dict[str, Any]]:
        """Fetches and processes entities for the current session, filtering for the current scene."""
        ent_res = await db.execute(
            select(WorldEntity).where(WorldEntity.session_id == state.session_id)
        )
        overrides = state.entity_states or {}
        normalized = {
            str(k).strip().upper(): v for k, v in overrides.items() if isinstance(v, dict)
        }
        merged_entities = [
            _client_entity(
                {c.name: getattr(e, c.name) for c in e.__table__.columns}, overrides, normalized
            )
            for e in ent_res.scalars().all()
        ]

        entity_lookup = {str(ent.get("id")): ent for ent in merged_entities if ent.get("id")}
        contained_ids = contained_item_ids(merged_entities)
        scene_key = _normalized_scene_id(state.current_scene_id)
        entities: list[dict[str, Any]] = []
        for ent in merged_entities:
            if not _visible_in_scene(ent, scene_key, contained_ids):
                continue
            if str(ent.get("item_type") or "").upper() not in {"CONTAINER", "CONTAINER_SWITCH"}:
                entities.append(ent)
                continue
            inventory = AdventureLogic.hydrate_container_inventory(
                ent.get("inventory"), entity_lookup
            )
            entities.append({**ent, "inventory": inventory})
        mark_active_companion(entities, overrides)
        mark_recruitable_npcs(entities, overrides)
        mark_attitudes(entities, overrides)
        mark_scene_quest_items(entities)
        status_catalog = get_status_catalog(None, overrides)
        elapsed_ticks = get_elapsed_ticks(state)
        snap = overrides.get(SESSION_MANIFEST_SNAPSHOT_KEY)
        snap_adv = snap.get("adventure") if isinstance(snap, dict) else None
        time_system = str(
            getattr(state, "time_system", None)
            or (snap_adv.get("time_system") if isinstance(snap_adv, dict) else None)
            or "calendar"
        )
        time_config = getattr(state, "time_config", None) or (
            snap_adv.get("time_config") if isinstance(snap_adv, dict) else None
        )
        mark_time_skips(entities, state, snap_adv)
        for ent in entities:
            if isinstance(ent.get("status_effects"), list) and ent["status_effects"]:
                ent["status_effects"] = enrich_status_effects_for_ui(
                    ent["status_effects"],
                    status_catalog,
                    elapsed_ticks,
                    time_system=time_system,
                    time_config=time_config if isinstance(time_config, dict) else None,
                )
        return entities

    @staticmethod
    def resolve_active_sequence(adventure: Any, state: SessionState) -> dict[str, Any] | None:
        """Resolves the current active sequence dictionary from an adventure template and session state."""
        sequence = shown_sequence(adventure, state)
        if sequence is None:
            return None
        return {**sequence, "progression_mode": progression_mode(adventure)}

    @staticmethod
    def evaluate_sequence_progress(
        adventure: Any,
        state: SessionState,
        avatar: Avatar,
        new_inventory_items: Optional[list[Any]] = None,
        new_scene_id: Optional[str] = None,
        updated_entities: Optional[list[Any]] = None,
        force_complete: bool = False,
        script_context: Optional[Any] = None,
        activate_scenes: bool = True,
    ) -> list[str]:
        """Completes the active sequence when its hard rules (or force_complete) are met."""
        return evaluate_sequence_progress(
            adventure,
            state,
            avatar,
            new_inventory_items=new_inventory_items,
            new_scene_id=new_scene_id,
            updated_entities=updated_entities,
            force_complete=force_complete,
            script_context=script_context,
            activate_scenes=activate_scenes,
        )

    @staticmethod
    def hydrate_container_inventory(
        inventory: Any, entity_lookup: dict[str, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Expands container inventory refs into item payloads used by the UI modal."""
        if not isinstance(inventory, list):
            return []

        hydrated: list[dict[str, Any]] = []
        for entry in inventory:
            if isinstance(entry, dict):
                item = dict(entry)
                item_id = str(item.get("id") or "").strip()
                resolved = entity_lookup.get(item_id) if item_id else None
                if resolved:
                    item.update({k: resolved[k] for k in ("stack", "locked") if k in resolved})
                    if isinstance(resolved.get("metadata_json"), dict):
                        item["metadata_json"] = dict(resolved["metadata_json"])
                item["image_url"] = AdventureLogic.resolve_existing_data_asset_url(
                    item.get("image_url")
                )
                hydrated.append(item)
                continue

            if isinstance(entry, str):
                item_id = entry.strip()
                if not item_id:
                    continue
                resolved = entity_lookup.get(item_id)
                if resolved:
                    hydrated.append(dict(resolved))
                else:
                    hydrated.append({"id": item_id, "name": item_id})

        return hydrated

    @staticmethod
    async def build_sheet_snapshot(avatar: Avatar, state: SessionState, db: AsyncSession) -> dict:
        """Builds a serialisable character-sheet snapshot."""
        return await build_sheet_snapshot(
            avatar,
            state,
            db,
            manifest_snapshot=AdventureLogic.extract_manifest_snapshot(state),
            session_manifest=AdventureLogic.resolve_manifest_for_state(state),
            asset_snapshot=AdventureLogic.extract_asset_snapshot(state),
            session_profile_image=AdventureLogic.resolve_session_asset(
                state, "protagonist", avatar.profile_image
            ),
        )

    @staticmethod
    async def get_all_scene_metadata(
        db: AsyncSession,
        template_id: Optional[str],
        session_id: Optional[str] = None,
        images: Optional[SceneImagePicker] = None,
    ) -> dict:
        """Scene data by id; ``images`` picks each image for the session's time of day."""
        picker = images or SceneImagePicker()
        if session_id:
            scene_res = await db.execute(
                select(WorldScene).where(WorldScene.session_id == session_id)
            )
        elif template_id:
            scene_res = await db.execute(
                select(WorldScene).where(WorldScene.template_id == template_id)
            )
        else:
            return {}
        metadata = {}
        for s in scene_res.scalars().all():
            raw_zone = getattr(s, "dynamic_zone", None)
            norm_zone = normalize_dynamic_zone(raw_zone) if isinstance(raw_zone, dict) else None
            is_unmaterialized = bool(
                session_id and norm_zone and (raw_zone or {}).get("materialized") is not True
            )
            entry = {
                "id": s.id,
                "label": s.label,
                "description": s.description or "",
                "image_url": AdventureLogic.resolve_existing_data_asset_url(
                    picker.url(s.id, s.image_url, s.image_variants)
                ),
                "decorative_objects": [
                    str(d) for d in (s.decorative_objects or []) if isinstance(d, (str, int, float))
                ],
                "dynamic_zone": norm_zone,
                "is_dynamic": bool(norm_zone),
            }
            if is_unmaterialized:
                entry["is_unknown"] = True
            metadata[MapEngine._safe_id(s.id)] = entry
        return metadata

    @staticmethod
    async def get_npc_metadata(
        db: AsyncSession, template_id: Optional[str], session_id: Optional[str] = None
    ) -> dict:
        if session_id:
            npc_query = select(WorldEntity).where(
                WorldEntity.session_id == session_id, WorldEntity.entity_type.in_(["NPC", "npc"])
            )
        elif template_id:
            npc_query = select(WorldEntity).where(
                WorldEntity.template_id == template_id, WorldEntity.entity_type.in_(["NPC", "npc"])
            )
        else:
            return {}
        npcs = (await db.execute(npc_query)).scalars().all()
        # NPCs and the protagonist get distinct voices (cast when none is stored); a session
        # keeps them from then on (saved with the caller's next commit).
        voices, protagonist = await cast_adventure_voices(
            db, npcs, template_id, session_id, keep=True
        )
        metadata: dict[str, Any] = {
            npc.id: {
                "name": npc.name,
                "description": npc.description,
                "image_url": npc.image_url,
                "voice": voices.get(npc.id),
                "entity_type": "NPC",
            }
            for npc in npcs
        }
        if protagonist:
            metadata[PROTAGONIST_VOICE_KEY] = protagonist
        return metadata

    @staticmethod
    async def delete_adventure(db: AsyncSession, template_id: str):
        """
        Deletes an adventure template and all associated content.
        Decouples game sessions so they remain playable.
        """
        from backend.engine.media.media_engine import MediaEngine

        # 1. Preserve session playability by detaching session-owned rows from template refs.
        session_avatar_query = select(GameSession.avatar_id).where(
            GameSession.template_id == template_id
        )
        session_avatar_ids = (await db.execute(session_avatar_query)).scalars().all()
        if session_avatar_ids:
            await db.execute(
                update(Avatar).where(Avatar.id.in_(session_avatar_ids)).values(template_id=None)
            )

        # Detach sessions and session states
        await db.execute(
            update(GameSession)
            .where(GameSession.template_id == template_id)
            .values(template_id=None)
        )
        await db.execute(
            update(SessionState)
            .where(SessionState.template_id == template_id)
            .values(template_id=None)
        )

        # Detach session maps
        await db.execute(
            update(WorldMap)
            .where(WorldMap.template_id == template_id, WorldMap.session_id.is_not(None))
            .values(template_id=None)
        )

        # 2. Delete only template-owned avatars that are not used by any session.
        await db.execute(
            delete(Avatar).where(
                Avatar.template_id == template_id,
                ~Avatar.id.in_(select(GameSession.avatar_id)),
            )
        )

        await db.execute(delete(EditorChange).where(EditorChange.template_id == template_id))

        # 3. Delete World Content
        for model in (WorldExit, WorldEntity, WorldScene):
            await db.execute(
                delete(model).where(model.template_id == template_id, model.session_id.is_(None))
            )
        await db.execute(
            delete(WorldMap).where(
                WorldMap.template_id == template_id, WorldMap.session_id.is_(None)
            )
        )

        # 4. Finally delete the template itself
        await db.execute(delete(AdventureTemplate).where(AdventureTemplate.id == template_id))

        await db.commit()

        # 5. Always clean up template-owned library assets.
        # Session visuals are now copied into session folders when sessions are created.
        await MediaEngine.cleanup_adventure_assets(template_id)

    @staticmethod
    def build_awards_payload(
        user_earned_awards: list[dict] | None,
        adventure_awards: list[dict] | None,
        adventure_id: str | None = None,
        session_id: str | None = None,
    ) -> list[dict]:
        """Builds an adventure's awards list including universal global awards and earned status."""
        from backend.core.awards import GLOBAL_AWARDS

        earned = user_earned_awards or []
        adv_awards = [dict(aw) for aw in (adventure_awards or [])]
        known_keys = {aw.get("key") for aw in adv_awards if aw.get("key")}

        # Include universal global awards applicable to all adventures
        for global_award in GLOBAL_AWARDS:
            g_key = global_award.get("key")
            if g_key and g_key not in known_keys:
                adv_awards.append(dict(global_award))
                known_keys.add(g_key)

        result: list[dict] = []
        for aw in adv_awards:
            k = aw.get("key")
            is_earned = any(
                ea.get("key") == k
                and (
                    ea.get("template_id") == adventure_id
                    or ea.get("adventure_id") == adventure_id
                    or (session_id and ea.get("session_id") == session_id)
                )
                for ea in earned
            )
            result.append(
                {
                    **aw,
                    "is_earned": is_earned,
                }
            )

        # Include custom or unregistered earned awards for this adventure/session
        for ea in earned:
            k = ea.get("key")
            if not k or k in known_keys:
                continue
            if (
                ea.get("template_id") == adventure_id
                or ea.get("adventure_id") == adventure_id
                or (session_id and ea.get("session_id") == session_id)
            ):
                known_keys.add(k)
                result.append(
                    {
                        **ea,
                        "is_earned": True,
                    }
                )

        return result
