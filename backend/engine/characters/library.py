"""Library characters: sheets a player keeps outside any adventure, their portraits and ``.twe``.

Spec: docs/specs/selectable_protagonists.md (section 6). A library sheet has the shape of a
hero preset (``sheet.py``); its id is the ``UserCharacter`` row id. Portraits live in
``data/characters/<user_id>/`` and are only ever built from the authenticated user's id and
a fresh UUID, never from request data.
"""

from __future__ import annotations

import io
import os
import uuid
from copy import deepcopy
from typing import Any, Optional

from PIL import Image

from backend.engine.adventures.entity_bundle import EntityBundle, EntityBundleError
from backend.engine.characters.sheet import normalize_sheet
from backend.utils.image_files import local_image_file
from backend.utils.path_security import (
    assert_within_data_dir,
    local_path_to_data_url,
    safe_data_path,
    sanitize_path_component,
)

MAX_LIBRARY_CHARACTERS = 50
MAX_PORTRAIT_BYTES = 8 * 1024 * 1024
BUNDLE_KIND = "protagonist"
# Old protagonist bundles kept talents and special actions inside ``stats``.
_STATS_LISTS = ("talents", "special_actions")
# Old protagonist bundles: the start values of the vitals are their maxima.
_VITAL_MAXIMA = {"hp": "max_hp", "stamina": "max_stamina", "mana": "max_mana"}
_EXT_BY_FORMAT = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


class PortraitError(ValueError):
    """The uploaded portrait is not a usable image."""


def library_sheet(raw: Any, character_id: str) -> Optional[dict[str, Any]]:
    """A clean library sheet; the id is always the row id, never the client's."""
    return normalize_sheet(raw, sheet_id=character_id)


def library_card(character: Any) -> dict[str, Any]:
    """What the client gets for one library character."""
    return {
        "id": character.id,
        "sheet": character.sheet,
        "image_style": character.image_style,
        "favorite_deck_id": getattr(character, "favorite_deck_id", None),
        "updated_at": character.updated_at,
    }


# ---------------------------------------------------------------------------
# .twe
# ---------------------------------------------------------------------------


def bundle_entity(sheet: dict[str, Any]) -> dict[str, Any]:
    """The sheet as ``.twe`` entity data: no id (it is the exporter's row id), no image URL."""
    entity = deepcopy(sheet)
    entity.pop("id", None)
    entity.pop("profile_image", None)
    return entity


def sheet_from_bundle(bundle: EntityBundle, character_id: str) -> tuple[dict[str, Any], list[str]]:
    """The library sheet of a protagonist bundle, plus warnings for dropped data.

    Older bundles hold an adventure protagonist (items, talents in ``stats``, ``max_*``); their
    items belong to an adventure's starting kit and are dropped.
    """
    if bundle.kind != BUNDLE_KIND:
        raise EntityBundleError(f"Bundle kind '{bundle.kind}' is not a character.")
    entity = dict(bundle.entity) if isinstance(bundle.entity, dict) else {}
    warnings = _merge_legacy_fields(entity)
    entity.pop("profile_image", None)
    sheet = library_sheet(entity, character_id)
    if not sheet:
        raise EntityBundleError("The bundle's character has no name.")
    return sheet, warnings


def _merge_legacy_fields(entity: dict[str, Any]) -> list[str]:
    raw_stats = entity.get("stats")
    stats: dict[str, Any] = raw_stats if isinstance(raw_stats, dict) else {}
    for key in _STATS_LISTS:
        if not entity.get(key) and isinstance(stats.get(key), list):
            entity[key] = stats[key]
    for vital, maximum in _VITAL_MAXIMA.items():
        if entity.get(maximum) is not None:
            entity[vital] = entity[maximum]
    if entity.get("starting_inventory") or entity.get("starting_equipment"):
        return ["Starting items were dropped: in an adventure, the starting kit gives the items."]
    return []


# ---------------------------------------------------------------------------
# Portraits
# ---------------------------------------------------------------------------


def portrait_dir(user_id: str) -> str:
    """The user's portrait folder inside DATA_DIR (created on demand)."""
    safe_user = sanitize_path_component(user_id)
    if not safe_user:
        raise PortraitError("Invalid user.")
    folder = safe_data_path("characters", safe_user)
    os.makedirs(folder, exist_ok=True)
    return folder


def checked_portrait(data: bytes) -> tuple[bytes, str]:
    """The image bytes and their extension; raises ``PortraitError`` for anything else."""
    if not data or len(data) > MAX_PORTRAIT_BYTES:
        raise PortraitError("The portrait must be an image of at most 8 MB.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            detected = str(img.format or "").upper()
            img.verify()
    except Exception as exc:
        raise PortraitError("The file is not a readable image.") from exc
    ext = _EXT_BY_FORMAT.get(detected)
    if not ext:
        raise PortraitError("The portrait must be PNG, JPEG or WEBP.")
    return data, ext


def store_portrait(user_id: str, data: bytes, ext: str) -> str:
    """Write a checked portrait under a fresh name; returns its ``/data/`` URL."""
    if ext not in _EXT_BY_FORMAT.values():
        raise PortraitError("Unsupported image type.")
    path = assert_within_data_dir(os.path.join(portrait_dir(user_id), f"{uuid.uuid4().hex}.{ext}"))
    with open(path, "wb") as handle:
        handle.write(data)
    return local_path_to_data_url(path)


def read_portrait(url: Optional[str]) -> tuple[Optional[bytes], Optional[str]]:
    """Bytes and extension of a stored portrait, for the ``.twe`` export."""
    path = local_image_file(url)
    if not path:
        return None, None
    with open(path, "rb") as handle:
        data = handle.read()
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    return data, "jpg" if ext == "jpeg" else ext


def remove_portrait(user_id: str, url: Optional[str]) -> None:
    """Delete a replaced portrait, but only one inside the user's own folder."""
    path = local_image_file(url)
    if not path:
        return
    folder = os.path.realpath(portrait_dir(user_id))
    if os.path.dirname(os.path.realpath(path)) == folder:
        os.remove(path)


def portrait_prompt(sheet: dict[str, Any], prompt: Optional[str] = None) -> str:
    """The portrait prompt: the author's own text, else built from the sheet."""
    if prompt and prompt.strip():
        return prompt.strip()[:1500]
    parts = [f"Character portrait of {sheet.get('name') or 'a hero'}"]
    if sheet.get("role"):
        parts.append(str(sheet["role"]))
    if sheet.get("appearance"):
        parts.append(str(sheet["appearance"]))
    elif sheet.get("description"):
        parts.append(str(sheet["description"])[:300])
    return ". ".join(parts) + ". Upper body, facing the viewer, detailed, no text."
