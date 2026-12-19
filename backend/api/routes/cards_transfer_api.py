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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import build_user_card_catalog, owned_deck
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.packages.content import LoadedPackage
from backend.engine.cards.packages.export import cards_package, deck_package
from backend.engine.cards.packages.pending import drop_pending, keep_pending, load_pending
from backend.engine.cards.packages.plan import Action, Collection, build_plan
from backend.engine.cards.packages.preview import plan_preview
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import (
    MAX_CARDS,
    MAX_PACKAGE_BYTES,
    SUFFIXES,
    PackageError,
    PackageMeta,
)
from backend.engine.cards.packages.store import carry_out, load_collection
from backend.engine.cards.packages.writer import write_package
from backend.models.user import User
from backend.utils.download_headers import attachment_disposition

router = APIRouter()
deck_router = APIRouter()

_FILENAME_UNSAFE = re.compile(r"[^\w-]+")


class ExportDeckPayload(BaseModel):
    package: PackageMeta = Field(default_factory=PackageMeta)


class ExportCardsPayload(ExportDeckPayload):
    card_ids: list[str] = Field(min_length=1, max_length=MAX_CARDS)


class ImportDecisions(BaseModel):
    """Answers to the plan; everything left out uses the plan's default."""

    cards: dict[str, Action] = Field(default_factory=dict, max_length=MAX_CARDS)
    deck: Optional[Action] = None


def _bad_request(exc: PackageError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


async def _collection(db: AsyncSession, user: User) -> Collection:
    return await load_collection(db, user.id, await build_user_card_catalog(db, user))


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
    own = await _collection(db, current_user)
    try:
        package = cards_package(payload.card_ids, own.catalog, own.cards, payload.package)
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
    own = await _collection(db, current_user)
    try:
        return await _download(db, deck_package(deck, own.catalog, own.cards, payload.package))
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
    own = await _collection(db, current_user)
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
    data = await run_in_threadpool(load_pending, user_id, import_id)
    if data is None:
        raise HTTPException(status_code=404, detail="The import has expired. Open the file again.")
    own = await _collection(db, current_user)
    try:
        package = await run_in_threadpool(read_package, data)
        result = await carry_out(
            db,
            user_id,
            build_plan(package, own),
            own,
            decisions=payload.cards,
            deck_decision=payload.deck,
        )
    except PackageError as exc:
        raise _bad_request(exc) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="Your collection changed in the meantime. Open the file again."
        ) from exc
    drop_pending(user_id, import_id)
    return {
        "added": result.added,
        "updated": result.updated,
        "kept": result.kept,
        "deck_id": result.deck_id,
        "deck_action": result.deck_action.value if result.deck_action else None,
    }
