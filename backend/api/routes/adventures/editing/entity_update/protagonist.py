"""Updates for the adventure cover and the protagonist."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import (
    _get_template_avatar,
)
from backend.api.routes.adventures.editing.entity_update.fields import (
    apply_vitals,
    copy_given,
    given,
)
from backend.api.routes.adventures.editing.entity_update.loadout import resolve_loadout
from backend.api.routes.adventures.editing.roster_item_sync import (
    carried_item_ids,
    sync_roster_items,
)
from backend.api.routes.adventures.editing.schemas import EntityUpdateRequest
from backend.engine.audio.elevenlabs_voices import storable_voice_or_none
from backend.engine.characters.character_view import CharacterAvatar as Avatar
from backend.engine.characters.character_view import mark_modified
from backend.engine.media.image_prompt_context import clean_appearance
from backend.engine.rules.item_logic import normalize_equipment_keys
from backend.models.adventure_template import AdventureTemplate

_PROFILE_FIELDS = (
    "name",
    "description",
    "goal",
    "character",
    "strength",
    "intelligence",
    "wisdom",
    "dexterity",
    "charisma",
    "armor_class",
    "exp",
)
_SCRIPT_FIELDS = (
    "on_hp_change_script",
    "on_hp_change_text",
    "on_status_change_script",
    "on_status_change_text",
)


async def update_cover(
    db: AsyncSession, template_id: str, adv: AdventureTemplate, payload: EntityUpdateRequest
) -> None:
    if given(payload, "name"):
        adv.title = payload.name
    if given(payload, "teaser"):
        adv.teaser = payload.teaser
    if given(payload, "description"):
        adv.original_prompt = payload.description
    if given(payload, "appearance"):
        adv.cover_appearance = clean_appearance(payload.appearance)


async def _update_items(
    db: AsyncSession,
    template_id: str,
    adv: AdventureTemplate,
    avatar: Avatar,
    payload: EntityUpdateRequest,
) -> None:
    inventory = (
        list(payload.inventory or [])
        if given(payload, "inventory")
        else list(avatar.inventory or [])
    )
    equipment = (
        normalize_equipment_keys(payload.equipment)
        if given(payload, "equipment")
        else normalize_equipment_keys(avatar.equipment)
    )
    previous_ids = carried_item_ids(adv)
    avatar.inventory, avatar.equipment = resolve_loadout(
        avatar.inventory, avatar.equipment, inventory, equipment
    )
    mark_modified(avatar, "inventory")
    mark_modified(avatar, "equipment")

    # Items of every character (and the library kit) stay in the inventory location.
    await sync_roster_items(db, adv, previous_ids)


def update_protagonist_scripts(
    adv: AdventureTemplate, avatar: Avatar, values: dict[str, Any]
) -> None:
    """HP/status trigger scripts of the character (the roster mirrors them into the manifest)."""
    sent = [f for f in _SCRIPT_FIELDS if values.get(f) is not None]
    if not sent:
        return
    stats = dict(avatar.stats or {})
    for field in sent:
        stats[field] = str(values[field]).strip()
    avatar.stats = stats
    mark_modified(avatar, "stats")


async def update_protagonist(
    db: AsyncSession, template_id: str, adv: AdventureTemplate, payload: EntityUpdateRequest
) -> None:
    avatar = await _get_template_avatar(db, template_id, payload.target_id)
    if not avatar:
        return
    copy_given(avatar, payload, _PROFILE_FIELDS)
    if given(payload, "appearance"):
        avatar.appearance = clean_appearance(payload.appearance)
    if given(payload, "voice"):
        avatar.voice = storable_voice_or_none(payload.voice)
    apply_vitals(avatar, payload)
    if given(payload, "inventory") or given(payload, "equipment"):
        await _update_items(db, template_id, adv, avatar, payload)
    sent_scripts = {f: getattr(payload, f) for f in _SCRIPT_FIELDS if given(payload, f)}
    update_protagonist_scripts(adv, avatar, sent_scripts)
