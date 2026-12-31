"""The stored state of an adventure template as one JSON dict, and writing such a state back.

Used to record what an edit changed in the database and to take it back later.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene

TemplateState = dict[str, dict[str, Any]]
_Row = AdventureTemplate | WorldScene | WorldExit | WorldEntity

_WORLD_MODELS: dict[str, type[Any]] = {
    "scene": WorldScene,
    "exit": WorldExit,
    "entity": WorldEntity,
}
_IGNORED_COLUMNS = frozenset({"pk", "template_id", "session_id", "created_at", "updated_at"})


def _columns(model: type[Any]) -> list[str]:
    return [c.key for c in model.__table__.columns if c.key not in _IGNORED_COLUMNS]


def _row_state(row: _Row) -> dict[str, Any]:
    return {name: getattr(row, name) for name in _columns(type(row))}


async def _load_rows(db: AsyncSession, template_id: str) -> dict[str, _Row]:
    adventure = await db.get(AdventureTemplate, template_id)
    rows: dict[str, _Row] = {"adventure": adventure} if adventure else {}
    for kind, model in _WORLD_MODELS.items():
        found = await db.execute(
            select(model).where(model.template_id == template_id, model.session_id.is_(None))
        )
        rows.update({f"{kind}:{row.id}": row for row in found.scalars()})
    return rows


async def read_template_state(db: AsyncSession, template_id: str) -> TemplateState:
    """All columns of the adventure and its template rows, keyed ``adventure``, ``scene:ID``, ..."""
    await db.flush()
    return {key: _row_state(row) for key, row in (await _load_rows(db, template_id)).items()}


def _write_columns(row: _Row, values: dict[str, Any]) -> None:
    for name, value in values.items():
        if getattr(row, name) == value:
            continue
        setattr(row, name, value)
        flag_modified(row, name)


async def write_template_state(db: AsyncSession, template_id: str, state: TemplateState) -> None:
    """Makes the stored rows equal to ``state``: changes columns, creates and deletes rows."""
    rows = await _load_rows(db, template_id)
    for key, row in rows.items():
        if key in state:
            _write_columns(row, state[key])
        elif key != "adventure":
            await db.delete(row)
    for key, values in state.items():
        if key not in rows and key != "adventure":
            model = _WORLD_MODELS[key.split(":", 1)[0]]
            db.add(model(**values, template_id=template_id, session_id=None))
    await db.flush()
