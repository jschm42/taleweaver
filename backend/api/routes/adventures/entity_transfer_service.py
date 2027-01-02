"""Builds and applies ``.twe`` entity bundles for the adventure editor.

Exports a single protagonist, NPC, or item (including its image) and imports such a
bundle into another adventure. NPC/item imports always create a new entity; a
protagonist import replaces the adventure's protagonist profile but keeps its
adventure-specific inventory and equipment.
"""

from __future__ import annotations

import os
import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, Column, Integer, String, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.assets import _build_uploaded_visual_path
from backend.api.routes.adventures.editor import _get_template_avatar
from backend.core.config import settings
from backend.engine.adventures.entity_bundle import (
    IMAGE_EXTENSIONS,
    EntityBundle,
    EntityBundleError,
    pack_entity_bundle,
)
from backend.engine.characters.character_view import CharacterAvatar
from backend.engine.characters.roster import ensure_roster
from backend.engine.characters.sheet import DEFAULT_HERO_ID
from backend.engine.characters.storage import store_roster
from backend.engine.rules.item_resources import (
    ITEM_RESOURCE_KEY,
    linked_item_id,
    store_item_resource,
)
from backend.engine.rules.item_stacks import ITEM_STACK_KEY, normalize_item_stack, store_item_stack
from backend.engine.rules.npc_routines import ROUTINE_KEY, normalize_routine_metadata, routine_of
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldEntity, WorldScene
from backend.utils.image_files import local_image_file
from backend.utils.path_security import (
    assert_within_data_dir,
)

KIND_BY_ENTITY_TYPE = {"NPC": "npc", "OBJECT": "item"}
ENTITY_TYPE_BY_KIND = {kind: entity_type for entity_type, kind in KIND_BY_ENTITY_TYPE.items()}
_VISUAL_TARGET_BY_KIND = {"protagonist": "protagonist", "npc": "npc", "item": "object"}

# Columns that belong to the hosting adventure/session and never travel in a bundle.
_ENTITY_EXCLUDED_KEYS = frozenset(
    {"pk", "id", "entity_type", "template_id", "session_id", "created_at", "updated_at"}
)
_ENTITY_IMPORT_COLUMNS = {
    col.name: col for col in WorldEntity.__table__.columns if col.name not in _ENTITY_EXCLUDED_KEYS
}

# Inventory and equipment reference adventure-specific item IDs, so they are not transferred.
_AVATAR_FIELDS = (
    "name",
    "role",
    "description",
    "goal",
    "character",
    "appearance",
    "hp",
    "max_hp",
    "stamina",
    "max_stamina",
    "mana",
    "max_mana",
    "exp",
    "strength",
    "dexterity",
    "intelligence",
    "wisdom",
    "charisma",
    "armor_class",
    "stats",
    "status_effects",
)
_AVATAR_IMPORT_COLUMNS = {name: Avatar.__table__.columns[name] for name in _AVATAR_FIELDS}

_ID_MAX_LENGTH = 30
_ID_INVALID_CHARS = re.compile(r"[^A-Z0-9_]+")


@dataclass
class ImportResult:
    kind: str
    entity_id: str
    name: str
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _TemplateIds:
    scenes: set[str]
    entities: dict[str, str]  # entity id -> entity_type

    @property
    def objects(self) -> set[str]:
        return {eid for eid, etype in self.entities.items() if etype == "OBJECT"}


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_entity_bundle(adv: AdventureTemplate, entity: WorldEntity) -> bytes:
    kind = KIND_BY_ENTITY_TYPE.get(str(entity.entity_type or "").upper())
    if not kind:
        raise EntityBundleError("Only NPCs and items can be exported.")
    data = {"id": entity.id}
    for name in _ENTITY_IMPORT_COLUMNS:
        if name != "image_url":
            data[name] = deepcopy(getattr(entity, name))
    image_bytes, image_ext = _read_local_image(entity.image_url)
    return pack_entity_bundle(
        EntityBundle(kind, data, image_bytes, image_ext, source_title=adv.title)
    )


def export_protagonist_bundle(adv: AdventureTemplate, avatar: Any) -> bytes:
    """A character (``CharacterAvatar``) as a protagonist bundle; its items stay behind."""
    data = {name: deepcopy(getattr(avatar, name)) for name in _AVATAR_FIELDS}
    image_bytes, image_ext = _read_local_image(avatar.profile_image)
    return pack_entity_bundle(
        EntityBundle("protagonist", data, image_bytes, image_ext, source_title=adv.title)
    )


def _read_local_image(url: Optional[str]) -> tuple[Optional[bytes], Optional[str]]:
    """Image bytes for the bundle; only real image files inside DATA_DIR qualify."""
    safe_path = local_image_file(url)
    if not safe_path:
        return None, None
    ext = os.path.splitext(safe_path)[1].lstrip(".").lower()
    if ext not in IMAGE_EXTENSIONS:
        return None, None
    with open(safe_path, "rb") as handle:
        return handle.read(), ext


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


async def import_entity_bundle(
    db: AsyncSession,
    adv: AdventureTemplate,
    bundle: EntityBundle,
    target_scene_id: Optional[str] = None,
) -> ImportResult:
    """Create a new NPC or item from the bundle inside ``adv``.

    ``target_scene_id`` places it in that scene (e.g. when imported from the scene editor);
    without it the bundle's own scene is used if it exists, else the start scene.
    """
    entity_type = ENTITY_TYPE_BY_KIND.get(bundle.kind)
    if not entity_type:
        raise EntityBundleError(f"Bundle kind '{bundle.kind}' is not an NPC or item.")

    ids = await _load_template_ids(db, adv.id)
    if not ids.scenes:
        raise EntityBundleError("Create at least one scene before importing NPCs or items.")

    values = _coerce_values(bundle.entity, _ENTITY_IMPORT_COLUMNS)
    if target_scene_id:
        if target_scene_id not in ids.scenes:
            raise EntityBundleError(f"Scene '{target_scene_id}' does not exist in this adventure.")
        values["current_scene_id"] = target_scene_id
    warnings: list[str] = []
    name = str(values.get("name") or "").strip() or f"Imported {bundle.kind.upper()}"
    new_id = _unique_id(bundle.entity.get("id") or name, set(ids.entities) | ids.scenes)
    if new_id != str(bundle.entity.get("id") or ""):
        warnings.append(f"ID changed to '{new_id}' to avoid a conflict.")

    values.update(
        name=name,
        description=str(values.get("description") or "").strip() or name,
        current_scene_id=await _resolve_scene(db, adv.id, values, ids, warnings),
        is_in_inventory=False,
        image_url=None,
    )
    _drop_missing_references(values, ids, warnings)
    if entity_type == "OBJECT" and isinstance(values.get("metadata_json"), dict):
        from backend.engine.rules.item_tags import ITEM_TAGS_KEY, store_item_tags
        from backend.engine.rules.resting import TIME_SKIP_KEY, store_time_skip

        meta = dict(values["metadata_json"])
        if ITEM_TAGS_KEY in meta:
            store_item_tags(meta, meta.get(ITEM_TAGS_KEY))
        if ITEM_RESOURCE_KEY in meta:
            store_item_resource(
                meta, meta.get(ITEM_RESOURCE_KEY), str(values.get("item_type") or "")
            )
        store_item_stack(meta, meta.get(ITEM_STACK_KEY), values.get("item_type"))
        store_time_skip(meta, meta.get(TIME_SKIP_KEY), values.get("item_type"))
        values["metadata_json"] = meta

    entity = WorldEntity(
        id=new_id, template_id=adv.id, session_id=None, entity_type=entity_type, **values
    )
    entity.image_url = _store_image(adv.id, bundle, new_id)
    db.add(entity)
    await db.commit()
    return ImportResult(bundle.kind, new_id, name, warnings)


async def _import_target(
    db: AsyncSession, adv: AdventureTemplate, character_id: Optional[str]
) -> CharacterAvatar:
    """The character the bundle replaces; a new one when the adventure has none."""
    avatar = await _get_template_avatar(db, adv.id, character_id)
    if avatar is not None:
        return avatar
    characters, selection = await ensure_roster(db, adv)
    store_roster(adv, [*characters, {"id": DEFAULT_HERO_ID, "name": "Hero"}], selection)
    created = await _get_template_avatar(db, adv.id, DEFAULT_HERO_ID)
    if created is None:
        raise EntityBundleError("The adventure has no room for another character.")
    return created


async def import_protagonist_bundle(
    db: AsyncSession,
    adv: AdventureTemplate,
    bundle: EntityBundle,
    character_id: Optional[str] = None,
) -> ImportResult:
    """Replace a character's profile, stats and portrait with the bundle.

    ``character_id`` names the character (else the preselected one); its items stay.
    """
    if bundle.kind != "protagonist":
        raise EntityBundleError(f"Bundle kind '{bundle.kind}' is not a protagonist.")

    avatar = await _import_target(db, adv, character_id)
    for name, value in _coerce_values(bundle.entity, _AVATAR_IMPORT_COLUMNS).items():
        setattr(avatar, name, value)
    avatar.name = str(avatar.name or "").strip() or "Hero"

    image_url = _store_image(adv.id, bundle, avatar.id.lower())
    if image_url:
        avatar.profile_image = image_url
    await db.commit()
    return ImportResult("protagonist", str(avatar.id), avatar.name)


async def _load_template_ids(db: AsyncSession, template_id: str) -> _TemplateIds:
    scene_res = await db.execute(
        select(WorldScene.id).where(
            WorldScene.template_id == template_id, WorldScene.session_id.is_(None)
        )
    )
    entity_res = await db.execute(
        select(WorldEntity.id, WorldEntity.entity_type).where(
            WorldEntity.template_id == template_id, WorldEntity.session_id.is_(None)
        )
    )
    return _TemplateIds(
        scenes=set(scene_res.scalars().all()),
        entities={row.id: str(row.entity_type or "").upper() for row in entity_res.all()},
    )


async def _resolve_scene(
    db: AsyncSession,
    template_id: str,
    values: dict[str, Any],
    ids: _TemplateIds,
    warnings: list[str],
) -> str:
    wanted = str(values.get("current_scene_id") or "")
    if wanted in ids.scenes:
        return wanted
    start_scene = await AdventureLogic.resolve_initial_scene_id(db, template_id)
    target = start_scene if start_scene in ids.scenes else sorted(ids.scenes)[0]
    warnings.append(f"Placed in scene '{target}' (original scene not found).")
    return target


def _drop_missing_routine_scenes(
    values: dict[str, Any], ids: _TemplateIds, warnings: list[str]
) -> None:
    metadata = dict(values.get("metadata_json") or {})
    routine = routine_of(metadata)
    known = [window for window in routine if window["scene_id"] in ids.scenes]
    if len(known) == len(routine):
        return
    warnings.append("Removed daily routine windows in scenes that do not exist in this adventure.")
    metadata[ROUTINE_KEY] = known
    normalize_routine_metadata(metadata)
    values["metadata_json"] = metadata


def _drop_missing_stack_places(
    values: dict[str, Any], ids: _TemplateIds, warnings: list[str]
) -> None:
    metadata = dict(values.get("metadata_json") or {})
    stack = normalize_item_stack(metadata.get(ITEM_STACK_KEY))
    known_ids = {i.upper() for i in (*ids.scenes, *ids.entities)}
    places = stack["places"] if stack else []
    known = [place for place in places if place["at"].upper() in known_ids]
    if stack is None or len(known) == len(places):
        return
    warnings.append("Removed stack places that do not exist in this adventure.")
    values["metadata_json"] = {**metadata, ITEM_STACK_KEY: {**stack, "places": known}}


def _drop_missing_resource_item(
    values: dict[str, Any], ids: _TemplateIds, warnings: list[str]
) -> None:
    metadata = dict(values.get("metadata_json") or {})
    linked = linked_item_id(metadata.get(ITEM_RESOURCE_KEY))
    if not linked or linked.upper() in {i.upper() for i in ids.entities}:
        return
    warnings.append(f"Removed the resource: the stack item '{linked}' is not in this adventure.")
    del metadata[ITEM_RESOURCE_KEY]
    values["metadata_json"] = metadata


def _drop_missing_references(
    values: dict[str, Any], ids: _TemplateIds, warnings: list[str]
) -> None:
    """Remove links to scenes/items that do not exist in the target adventure."""
    objects = ids.objects

    allowed = [s for s in values.get("allowed_scenes") or [] if s in ids.scenes]
    if len(allowed) != len(values.get("allowed_scenes") or []):
        warnings.append("Removed allowed scenes that do not exist in this adventure.")
    values["allowed_scenes"] = allowed
    _drop_missing_routine_scenes(values, ids, warnings)
    _drop_missing_stack_places(values, ids, warnings)
    _drop_missing_resource_item(values, ids, warnings)

    inventory = [i for i in values.get("inventory") or [] if _inventory_item_id(i) in objects]
    if len(inventory) != len(values.get("inventory") or []):
        warnings.append("Removed inventory items that do not exist in this adventure.")
    values["inventory"] = inventory

    if values.get("reveals_item_id") and values["reveals_item_id"] not in objects:
        warnings.append(f"Cleared reveal target '{values['reveals_item_id']}' (not found).")
        values["reveals_item_id"] = None

    missing = [i for i in values.get("combination_ingredients") or [] if i not in objects]
    if missing:
        warnings.append(f"Crafting ingredients missing in this adventure: {', '.join(missing)}.")
    metadata = values.get("metadata_json") if isinstance(values.get("metadata_json"), dict) else {}
    missing = [r for r in metadata.get("result_item_ids") or [] if r not in objects]
    if missing:
        warnings.append(f"Crafting results missing in this adventure: {', '.join(missing)}.")


def _inventory_item_id(item: Any) -> Optional[str]:
    if isinstance(item, dict):
        return item.get("id")
    return item if isinstance(item, str) else None


def _unique_id(raw_id: Any, taken: set[str]) -> str:
    base = _ID_INVALID_CHARS.sub("_", str(raw_id or "").upper()).strip("_")
    base = base[:_ID_MAX_LENGTH] or "IMPORTED"
    candidate = base
    suffix = 1
    while candidate in taken:
        suffix += 1
        tail = f"_{suffix}"
        candidate = f"{base[: _ID_MAX_LENGTH - len(tail)]}{tail}"
    return candidate


def _store_image(template_id: str, bundle: EntityBundle, token: str) -> Optional[str]:
    if not bundle.image_bytes or not bundle.image_ext:
        return None
    full_path = _build_uploaded_visual_path(
        template_id,
        _VISUAL_TARGET_BY_KIND[bundle.kind],
        f"image.{bundle.image_ext}",
        trusted_target_token=token,
    )
    safe_path = assert_within_data_dir(full_path)
    with open(safe_path, "wb") as handle:
        handle.write(bundle.image_bytes)
    rel_path = os.path.relpath(safe_path, settings.DATA_DIR).replace("\\", "/")
    return f"/data/{rel_path}"


# ---------------------------------------------------------------------------
# Value coercion (bundle JSON is untrusted input)
# ---------------------------------------------------------------------------

_MISSING = object()


def _coerce_values(data: dict[str, Any], columns: dict[str, Column]) -> dict[str, Any]:
    coerced: dict[str, Any] = {}
    for name, column in columns.items():
        if name not in data:
            continue
        value = _coerce_column_value(column, data[name])
        if value is not _MISSING:
            coerced[name] = value
    return coerced


def _coerce_column_value(column: Column, value: Any) -> Any:
    if value is None:
        return None if column.nullable else _MISSING
    column_type = column.type
    if isinstance(column_type, Boolean):
        return bool(value)
    if isinstance(column_type, Integer):
        return _coerce_int(value)
    if isinstance(column_type, String):
        return str(value)[: column_type.length] if column_type.length else str(value)
    if isinstance(column_type, JSON):
        return deepcopy(value) if isinstance(value, (dict, list)) else _MISSING
    return _MISSING


def _coerce_int(value: Any) -> Any:
    if isinstance(value, bool):
        return _MISSING
    try:
        return int(value)
    except (TypeError, ValueError):
        return _MISSING
