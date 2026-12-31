"""Records what an applied proposal changed in the adventure, and takes it back on request."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.adventures.json_changes import (
    RevertConflictError,
    json_changes,
    revert_changes,
)
from backend.engine.adventures.template_state import (
    TemplateState,
    read_template_state,
    write_template_state,
)
from backend.models.editor_change import EditorChange

_MAX_KEPT = 50
_TITLE_LENGTH = 120
_PLACE_COLUMNS = ("current_scene_id", "from_scene_id", "to_scene_id")


async def _drop_old_changes(db: AsyncSession, template_id: str) -> None:
    old = (
        select(EditorChange.id)
        .where(EditorChange.template_id == template_id)
        .order_by(EditorChange.created_at.desc(), EditorChange.id.desc())
        .offset(_MAX_KEPT)
    )
    ids = list((await db.execute(old)).scalars())
    if ids:
        await db.execute(delete(EditorChange).where(EditorChange.id.in_(ids)))


async def record_change(
    db: AsyncSession, template_id: str, title: str, before: TemplateState
) -> str:
    """Stores the difference to ``before``; returns the id for the undo. Does not commit."""
    after = await read_template_state(db, template_id)
    change = EditorChange(
        template_id=template_id,
        title=title[:_TITLE_LENGTH],
        changes=json_changes(before, after),
    )
    db.add(change)
    await db.flush()
    await _drop_old_changes(db, template_id)
    return change.id


def _held_by_removed(state: TemplateState, restored: TemplateState) -> str | None:
    """An element that stays but stands in, leads to or starts in a scene the undo removes."""
    removed = {key.partition(":")[2] for key in state.keys() - restored.keys()}
    manifest = restored.get("adventure", {}).get("original_manifest") or {}
    if manifest.get("start_scene_id") in removed:
        return "start scene"
    for key, row in restored.items():
        if removed & {row.get(name) for name in _PLACE_COLUMNS}:
            return key
    return None


async def undo_change(db: AsyncSession, template_id: str, change_id: str) -> EditorChange:
    """Takes a recorded change back completely, or not at all (409). Does not commit."""
    change = await db.get(EditorChange, change_id)
    if change is None or change.template_id != template_id:
        raise HTTPException(status_code=404, detail="This change can no longer be undone.")
    if change.undone_at is not None:
        raise HTTPException(status_code=409, detail="This change was already undone.")
    state = await read_template_state(db, template_id)
    try:
        restored = revert_changes(state, change.changes)
    except RevertConflictError as conflict:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot undo: this was changed again since ({conflict}).",
        ) from conflict
    holder = _held_by_removed(state, restored)
    if holder:
        raise HTTPException(
            status_code=409, detail=f"Cannot undo: '{holder}' still uses a scene this would remove."
        )
    await write_template_state(db, template_id, restored)
    change.undone_at = datetime.now(UTC)
    return change
