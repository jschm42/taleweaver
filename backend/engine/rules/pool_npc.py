"""Pool NPCs: characters that exist only as a template for copies.

An NPC with ``metadata_json["is_template"]`` (only ``true`` is stored) never appears itself.
In a session its row waits out of the game, and ``tw.npcs.spawn`` or ``clone`` put fresh copies
of it into scenes. In the editor it keeps a scene, which says where it belongs and decides with
which region it reaches a running session. Spec: docs/specs/npc_pool.md.
"""

from __future__ import annotations

from typing import Any

from backend.engine.rules.npc_pool import AWAY_SCENE_ID

POOL_NPC_KEY = "is_template"
_TRUE_WORDS = {"true", "yes", "1", "on"}


def _is_true(value: Any) -> bool:
    return value is True or str(value or "").strip().lower() in _TRUE_WORDS


def is_pool_npc(metadata: Any) -> bool:
    return isinstance(metadata, dict) and _is_true(metadata.get(POOL_NPC_KEY))


def store_pool_flag(metadata: dict[str, Any], value: Any) -> None:
    """Writes the flag in stored form, in place (``None`` = untouched)."""
    if value is not None:
        metadata[POOL_NPC_KEY] = value
    normalize_pool_metadata(metadata)


def normalize_pool_metadata(metadata: dict[str, Any]) -> None:
    """Only ``true`` is stored."""
    is_pool = is_pool_npc(metadata)
    metadata.pop(POOL_NPC_KEY, None)
    if is_pool:
        metadata[POOL_NPC_KEY] = True


def copy_metadata(metadata: Any) -> dict[str, Any]:
    """The metadata of a fresh copy: a character of its own, without a past defeat."""
    source = metadata if isinstance(metadata, dict) else {}
    return {k: v for k, v in source.items() if k not in (POOL_NPC_KEY, "is_defeated")}


def session_placement(entity: Any) -> dict[str, Any]:
    """Row values that keep a pool NPC out of a new session's world; empty for everyone else."""
    if str(entity.entity_type or "").upper() != "NPC" or not is_pool_npc(entity.metadata_json):
        return {}
    return {"current_scene_id": AWAY_SCENE_ID, "spatial_position": None, "is_hidden": True}


def in_play(entities: Any) -> list[Any]:
    """The entities without pool NPCs, for everything that seeds single characters."""
    return [entity for entity in entities if not session_placement(entity)]
