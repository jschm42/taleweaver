"""Assistant patches that delete an element (``delete_npc``, ``delete_scene``, ...).

A deletion is always a proposal of its own with exactly one patch, so the author confirms each
one separately. It runs through the editor's own delete endpoints.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.story_crud import delete_editor_quest
from backend.api.routes.adventures.editing.world_crud import (
    delete_editor_entity,
    delete_editor_exit,
    delete_editor_scene,
)
from backend.models.user import User
from backend.schemas.validation import FixProposalEntityPatch

DELETE_PREFIX = "delete_"
_ENDPOINTS: dict[str, Callable[..., Awaitable[Any]]] = {
    "delete_scene": delete_editor_scene,
    "delete_exit": delete_editor_exit,
    "delete_npc": delete_editor_entity,
    "delete_object": delete_editor_entity,
    "delete_quest": delete_editor_quest,
}
SEPARATE_MESSAGE = "a deletion must be a proposal of its own"


def is_delete_type(target_type: str) -> bool:
    return target_type in _ENDPOINTS


def deleted_kind(target_type: str) -> str:
    """The element kind a delete patch removes, e.g. ``npc``."""
    return target_type.removeprefix(DELETE_PREFIX)


async def apply_delete_patch(
    db: AsyncSession, template_id: str, patch: FixProposalEntityPatch, user: User
) -> str:
    """Deletes the element (and commits); HTTP 404 when it is gone already."""
    target_id = str(patch.target_id or "").strip()
    await _ENDPOINTS[patch.target_type](template_id, target_id, db=db, current_user=user)
    return f"{patch.target_type}:{target_id}"
