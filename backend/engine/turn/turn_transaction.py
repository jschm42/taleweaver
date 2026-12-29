"""Keeps the database free for others while a turn waits for a model.

SQLite allows one writer at a time. A turn that saved something and then waited for a model
would block every other write on the server, so everything that waits (LLM calls, images) calls
``release_write_lock`` first. What is saved this way stays saved when the turn breaks off; the
open-turn marker (``open_turn``) makes sure that a retry does not apply it twice.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.turn.open_turn import mark_applying


async def has_open_writes(db: AsyncSession) -> bool:
    """Whether the session holds the write lock (pending changes are flushed first)."""
    await db.flush()
    if not db.in_transaction():
        return False
    raw = await (await db.connection()).get_raw_connection()
    # The driver opens a transaction with the first write; reads alone hold no lock.
    return bool(getattr(raw.driver_connection, "in_transaction", True))


async def release_write_lock(db: Any, state: Any = None, *, outcome_started: bool = True) -> None:
    """Commits what is open, so that no other writer waits during the following model call.

    ``outcome_started``: the open writes belong to the outcome of the player's message.
    """
    if not isinstance(db, AsyncSession) or not await has_open_writes(db):
        return
    if outcome_started and state is not None:
        mark_applying(state)
    await db.commit()


async def release_turn_lock(manager: Any) -> None:
    """``release_write_lock`` for code that only knows the turn manager."""
    await release_write_lock(
        getattr(manager, "db", None),
        getattr(manager, "state", None),
        outcome_started=bool(getattr(manager, "outcome_started", False)),
    )


async def reload_after_wait(manager: Any) -> None:
    """Reads session state and avatar again: another request may have changed them meanwhile.

    Only right after ``release_turn_lock`` and the model call, when nothing is pending.
    """
    db = getattr(manager, "db", None)
    if not isinstance(db, AsyncSession):
        return
    for row in (manager.state, manager.avatar):
        info = inspect(row, raiseerr=False)
        if info is None or not getattr(info, "persistent", False) or info.modified:
            continue
        await db.refresh(row, attribute_names=[c.key for c in info.mapper.column_attrs])
