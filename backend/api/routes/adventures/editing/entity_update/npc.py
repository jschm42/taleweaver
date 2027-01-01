"""NPC-specific updates."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.editing.entity_update.fields import (
    clipped_or_none,
    copy_given,
    given,
    put_metadata,
    ref_ids,
    template_rows,
    validated_scene_ref,
)
from backend.api.routes.adventures.editing.entity_update.item_holders import (
    INVENTORY_LOCATION,
    take_new_items,
)
from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest
from backend.engine.attitudes.core import store_attitude
from backend.engine.audio.elevenlabs_voices import storable_voice_or_none
from backend.engine.checks.authored import store_authored_checks
from backend.engine.conversations.npc_fields import CONVERSATION_FIELDS, store_conversation_fields
from backend.engine.interaction.location_context import normalize_npc_type
from backend.engine.rules.npc_memory import store_memory_slots
from backend.engine.rules.npc_routines import ROUTINE_KEY, STAY_KEY, store_routine_fields
from backend.engine.rules.pool_npc import store_pool_flag
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity

_NPC_SCRIPT_FIELDS = (
    "on_defeat_script",
    "on_defeat_text",
    "on_protagonist_enters_scene_script",
    "on_protagonist_enters_scene_text",
    "on_interact_script",
    "on_interact_text",
    "on_receive_item_script",
    "on_receive_item_text",
    "on_recruit_success_script",
    "on_recruit_success_text",
    "on_recruit_failure_script",
    "on_recruit_failure_text",
    "reveal_guard_expression",
)


async def _update_inventory(
    db: AsyncSession,
    template_id: str,
    adv: AdventureTemplate,
    npc: WorldEntity,
    payload: EntityUpdateRequest,
) -> None:
    """Store the NPC inventory; new items leave their previous holder, all are carried."""
    previous = npc.inventory
    npc.inventory = list(payload.inventory or [])
    flag_modified(npc, "inventory")
    await take_new_items(db, adv, npc, previous)
    carried = ref_ids(npc.inventory)
    if not carried:
        return
    for item in await template_rows(db, WorldEntity, template_id, WorldEntity.id.in_(carried)):
        item.is_in_inventory = True
        item.current_scene_id = INVENTORY_LOCATION


def _update_voice(npc: WorldEntity, payload: EntityUpdateRequest) -> None:
    """Stores a list voice id or "custom:<id>"; anything else falls back to automatic casting."""
    if given(payload, "voice"):
        npc.voice = storable_voice_or_none(payload.voice)


def _update_movement(npc: WorldEntity, payload: EntityUpdateRequest) -> None:
    if given(payload, "moveable"):
        npc.moveable = bool(payload.moveable)
        npc.movement_type = "MOVABLE" if npc.moveable else "STATIONARY"
    if given(payload, "allowed_scenes"):
        npc.allowed_scenes = list(payload.allowed_scenes or [])
    if given(payload, "notes"):
        npc.notes = (payload.notes or "").strip() or None


async def update_npc(
    db: AsyncSession,
    template_id: str,
    adv: AdventureTemplate,
    npc: WorldEntity,
    payload: EntityUpdateRequest,
) -> None:
    copy_given(npc, payload, ("goal", "character", "is_killable"))
    if given(payload, "npc_type"):
        npc.npc_type = normalize_npc_type(payload.npc_type)
    if given(payload, "inventory"):
        await _update_inventory(db, template_id, adv, npc, payload)
    _update_movement(npc, payload)
    _update_voice(npc, payload)

    metadata_json = dict(npc.metadata_json or {})
    put_metadata(metadata_json, payload, _NPC_SCRIPT_FIELDS, empty_as_none=False)
    if given(payload, "memory_slots"):
        store_memory_slots(metadata_json, payload.memory_slots)
    if given(payload, "attitude"):
        store_attitude(metadata_json, payload.attitude)
    store_authored_checks(metadata_json, {"checks": payload.checks, "red_lines": payload.red_lines})
    store_conversation_fields(
        metadata_json, {key: getattr(payload, key) for key in CONVERSATION_FIELDS}
    )
    store_routine_fields(
        metadata_json, {key: getattr(payload, key) for key in (ROUTINE_KEY, STAY_KEY)}
    )
    store_pool_flag(metadata_json, payload.is_template)
    npc.metadata_json = metadata_json
    flag_modified(npc, "metadata_json")

    if given(payload, "is_hidden"):
        npc.is_hidden = bool(payload.is_hidden)
    if given(payload, "reveal_rule"):
        npc.reveal_rule = clipped_or_none(payload.reveal_rule, 500)
    if given(payload, "spatial_position"):
        npc.spatial_position = clipped_or_none(payload.spatial_position, 255)
    if given(payload, "current_scene_id"):
        npc.current_scene_id = await validated_scene_ref(db, template_id, payload.current_scene_id)
