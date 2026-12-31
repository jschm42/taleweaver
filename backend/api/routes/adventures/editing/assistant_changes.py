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
    await write_template_state(db, template_id, restored)
    change.undone_at = datetime.now(UTC)
    return change
