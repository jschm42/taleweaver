"""Import and export of ``.cardz`` and ``.deckz`` packages (``engine/cards/packages/``).

* ``POST /cards/export``: own cards as one ``.cardz``.
* ``POST /decks/{deck_id}/export``: a deck as ``.deckz``.
* ``POST /cards/import/preview``: checks an uploaded package and returns the import plan.
* ``POST /cards/import/{import_id}``: carries out the plan with the player's decisions.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import owned_deck
from backend.api.routes.cards_import_flow import import_package, own_collection
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.packages.content import LoadedPackage
from backend.engine.cards.packages.export import cards_package, deck_package
from backend.engine.cards.packages.pending import drop_pending, keep_pending, load_pending
from backend.engine.cards.packages.plan import (
    Action,
    build_plan,
    is_locked_deck,
    local_deck_hash,
)
from backend.engine.cards.packages.preview import plan_preview
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import (
    MAX_CARDS,
    MAX_PACKAGE_BYTES,
    SUFFIXES,
    PackageError,
    PackageMeta,
    ReleaseConflictError,
)
from backend.engine.cards.packages.writer import write_package
from backend.models.user import User
from backend.utils.download_headers import attachment_disposition

router = APIRouter()
deck_router = APIRouter()

_FILENAME_UNSAFE = re.compile(r"[^\w-]+")


class ExportDeckPayload(BaseModel):
    package: PackageMeta = Field(default_factory=PackageMeta)
    # Give works that changed since their last release the next version instead of refusing.
    raise_versions: bool = False


class ExportCardsPayload(ExportDeckPayload):
    card_ids: list[str] = Field(min_length=1, max_length=MAX_CARDS)


class ImportDecisions(BaseModel):
    """Answers to the plan; everything left out uses the plan's default."""

    cards: dict[str, Action] = Field(default_factory=dict, max_length=MAX_CARDS)
    deck: Optional[Action] = None


def _bad_request(exc: PackageError) -> HTTPException:
    if isinstance(exc, ReleaseConflictError):
        return HTTPException(
            status_code=409, detail={"message": str(exc), "changed_since_release": exc.names}
        )
    return HTTPException(status_code=400, detail=str(exc))


async def _download(db: AsyncSession, package: LoadedPackage) -> Response:
    data = await run_in_threadpool(write_package, package)
    await db.commit()  # origin ids given by this export
    name = _FILENAME_UNSAFE.sub("_", package.info.title).strip("_")[:60] or "talewyrd"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": attachment_disposition(name + SUFFIXES[package.kind])},
    )


@router.post("/export")
async def export_cards(
    payload: ExportCardsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    own = await own_collection(db, current_user)
    try:
        package = cards_package(
            payload.card_ids,
            own.catalog,
            own.cards,
            payload.package,
            username=current_user.username,
            raise_versions=payload.raise_versions,
        )
        return await _download(db, package)
    except PackageError as exc:
        raise _bad_request(exc) from exc


@deck_router.post("/{deck_id}/export")
async def export_deck(
    deck_id: str,
    payload: ExportDeckPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    deck = await owned_deck(db, deck_id, current_user)
    own = await own_collection(db, current_user)
    try:
        package = deck_package(
            deck,
            own.catalog,
            own.cards,
            payload.package,
            deck_content=local_deck_hash(deck, own.catalog),
            username=current_user.username,
            raise_versions=payload.raise_versions,
            is_original=is_locked_deck(deck, own.catalog),
            core_rows=own.core,
        )
        return await _download(db, package)
    except PackageError as exc:
        raise _bad_request(exc) from exc


@router.post("/import/preview")
async def preview_import(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    user_id = current_user.id
    data = await file.read(MAX_PACKAGE_BYTES + 1)
    own = await own_collection(db, current_user)
    try:
        package = await run_in_threadpool(read_package, data, file.filename or "")
        preview = await run_in_threadpool(plan_preview, build_plan(package, own), own)
    except PackageError as exc:
        raise _bad_request(exc) from exc
    import_id = await run_in_threadpool(keep_pending, user_id, data)
    return {"import_id": import_id, **preview}


@router.post("/import/{import_id}")
async def confirm_import(
    import_id: str,
    payload: ImportDecisions,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    user_id = current_user.id
    pending = await run_in_threadpool(load_pending, user_id, import_id)
    if pending is None:
        raise HTTPException(status_code=404, detail="The import has expired. Start it again.")
    data, origin = pending
    own = await own_collection(db, current_user)
    try:
        package = await run_in_threadpool(read_package, data)
        package.set_origin(origin)
        plan = build_plan(package, own)
        result = await import_package(db, user_id, plan, own, payload.cards, payload.deck)
    except PackageError as exc:
        raise _bad_request(exc) from exc
    drop_pending(user_id, import_id)
    return result
