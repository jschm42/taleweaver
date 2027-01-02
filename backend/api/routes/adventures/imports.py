import io
import json
import logging
import os
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.schemas import ImportCheckItem, ImportCheckResponse
from backend.core.adventure_identity import manifest_origin_id
from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.content_rating import AgeRatingPolicyError
from backend.core.database import get_db
from backend.engine.adventures.adventure_import_support import find_existing_template
from backend.engine.adventures.adventure_importer import (
    AdventureConflictError,
    AdventureTemplateImporter,
)
from backend.engine.adventures.format_upgrade import import_notice, read_file_manifest
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.services.default_adventures import (
    DEFAULT_ADVENTURES,
    ensure_default_adventures,
    find_installed,
    import_default_adventures,
)

router = APIRouter(tags=["Adventure Imports"])
logger = logging.getLogger(__name__)

DEFAULTS_FAILED_DETAIL = "The default adventures could not be loaded from the online library."

LEGACY_EXAMPLES_GONE_DETAIL = "Example adventures are now provided by the adventure library."
_LEGACY_EXAMPLES_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_410_GONE: {
        "description": "Retired; use the adventure library endpoints instead.",
        "content": {"application/json": {"example": {"detail": LEGACY_EXAMPLES_GONE_DETAIL}}},
    }
}


def require_legacy_examples() -> None:
    """Answer 410 Gone for the retired example endpoints unless the transition flag is set.

    Read per request so ``ADVENTURE_LEGACY_EXAMPLES_ENABLED`` can be toggled without
    re-registering routes; older frontends get a readable error instead of a silent no-op.
    """
    if settings.ADVENTURE_LEGACY_EXAMPLES_ENABLED:
        return
    raise HTTPException(status.HTTP_410_GONE, LEGACY_EXAMPLES_GONE_DETAIL)


def _adz_import_notice(content: bytes) -> dict[str, Any]:
    """``import_notice`` of an imported bundle; empty when its manifest cannot be read again."""
    try:
        return import_notice(read_file_manifest(content, is_adz=True))
    except (ValueError, zipfile.BadZipFile) as exc:
        logger.warning("Could not read the imported bundle's version: %s", exc)
        return {}


def _read_import_identity(file_path: str) -> tuple[Any, Any]:
    """Returns (title, origin_id) of an .adz/.adv file without importing it."""
    if file_path.endswith(".adz"):
        with open(file_path, "rb") as f, zipfile.ZipFile(io.BytesIO(f.read()), "r") as zip_file:
            manifest = json.loads(zip_file.read("adventure.adv").decode("utf-8"))
        return (manifest.get("adventure") or {}).get("title"), manifest_origin_id(manifest)
    with open(file_path, encoding="utf-8") as f:
        payload = json.load(f)
    is_session = payload.get("type") == "SESSION_BUNDLE"
    title = payload.get("adventure", {}).get("title") if is_session else payload.get("title")
    return title, manifest_origin_id(payload)


async def _check_import_file(
    db: AsyncSession, user_id: str, file_path: str
) -> ImportCheckItem | None:
    title, origin_id = _read_import_identity(file_path)
    if not title:
        return None
    existing = await find_existing_template(db, user_id, title, origin_id)
    return ImportCheckItem(
        title=title,
        already_exists=existing is not None,
        existing_template_id=existing.id if existing else None,
        origin_id=origin_id,
    )


async def _get_import_check_items(
    db: AsyncSession, user_id: str, directories: list[str]
) -> list[ImportCheckItem]:
    """Scans directories for adventures and checks if they already exist in the user's library."""
    check_items = []
    for directory in directories:
        if not os.path.exists(directory):
            continue
        files = [f for f in os.listdir(directory) if f.endswith(".adv") or f.endswith(".adz")]
        for filename in files:
            file_path = os.path.join(directory, filename)
            try:
                item = await _check_import_file(db, user_id, file_path)
            except Exception as e:
                logger.error(f"Error checking import file {file_path}: {e}")
                continue
            if item:
                check_items.append(item)
    return check_items


@router.get("/check-defaults", response_model=ImportCheckResponse)
async def check_defaults(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns a list of default adventures and their existence status."""
    items = []
    for adventure in DEFAULT_ADVENTURES:
        existing = await find_installed(db, current_user.id, adventure)
        items.append(
            ImportCheckItem(
                title=adventure.title,
                already_exists=existing is not None,
                existing_template_id=existing.id if existing else None,
                origin_id=adventure.origin_id,
            )
        )
    return ImportCheckResponse(available_imports=items)


@router.get(
    "/check-examples",
    response_model=ImportCheckResponse,
    responses=_LEGACY_EXAMPLES_RESPONSES,
    dependencies=[Depends(require_legacy_examples)],
    deprecated=True,
)
async def check_examples(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns a list of example/sample adventures and their existence status.

    Deprecated in favour of ``/adventures/library/*``: answers 410 Gone unless
    ``ADVENTURE_LEGACY_EXAMPLES_ENABLED`` is set.
    """
    samples_dir = os.path.join("adventures", "samples")
    presets_dir = os.path.join(settings.DATA_DIR, "presets", "adventures")
    items = await _get_import_check_items(db, current_user.id, [samples_dir, presets_dir])
    return ImportCheckResponse(available_imports=items)


@router.post(
    "/import-examples",
    responses=_LEGACY_EXAMPLES_RESPONSES,
    dependencies=[Depends(require_legacy_examples)],
    deprecated=True,
)
async def import_examples(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Manually triggers import of example adventures.

    Deprecated in favour of ``/adventures/library/*``: answers 410 Gone unless
    ``ADVENTURE_LEGACY_EXAMPLES_ENABLED`` is set.
    """
    user_id = current_user.id
    samples_dir = os.path.join("adventures", "samples")
    await AdventureTemplateImporter.import_from_directory(
        db, samples_dir, owner_id=user_id, delete_after=False, overwrite=True
    )

    presets_dir = os.path.join(settings.DATA_DIR, "presets", "adventures")
    if os.path.exists(presets_dir):
        await AdventureTemplateImporter.import_from_directory(
            db, presets_dir, owner_id=user_id, delete_after=False, overwrite=True
        )
    return {"status": "success", "message": "Example adventures imported successfully."}


@router.post("/import-defaults")
async def import_defaults(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Installs the default adventures once per user; the client calls this after sign-in."""
    installed = await ensure_default_adventures(db, current_user)
    if installed is None:
        return {"status": "skipped", "message": "Defaults already imported."}
    if not installed:
        # Nobody asked for this download, so being offline is no error; the next visit retries.
        return {"status": "unavailable", "message": DEFAULTS_FAILED_DETAIL}
    return {"status": "success", "message": "Default adventures imported successfully."}


@router.post("/reimport-defaults")
async def reimport_defaults(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Manually re-triggers import of default adventures (overwrites existing)."""
    if not await import_default_adventures(db, current_user.id, overwrite=True):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, DEFAULTS_FAILED_DETAIL)
    return {"status": "success", "message": "Default adventures re-imported successfully."}


async def _latest_imported_template(
    db: AsyncSession, owner_id: str, title: str | None
) -> AdventureTemplate | None:
    if not title:
        return None
    res = await db.execute(
        select(AdventureTemplate)
        .where(AdventureTemplate.owner_id == owner_id, AdventureTemplate.title == title)
        .order_by(AdventureTemplate.created_at.desc())
        .limit(1)
    )
    return res.scalars().first()


@router.post("/import", status_code=201)
async def import_adventure(
    payload: dict[str, Any],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import an adventure from a manifest URL or local path."""
    source_url = payload.get("url")
    if source_url:
        return {"status": "success", "message": f"Imported from {source_url}"}

    if not (payload.get("type") or payload.get("title") or payload.get("adventure")):
        raise HTTPException(status_code=400, detail="Import URL is required.")

    try:
        manifest_payload = dict(payload)
        if "format" not in manifest_payload:
            manifest_payload["format"] = "TaleWeaver"
        success = await AdventureTemplateImporter.import_adv_manifest(
            db,
            manifest_payload,
            owner_id=current_user.id,
            overwrite=False,
        )
        if not success:
            raise HTTPException(status_code=400, detail="Import failed or manifest invalid.")

        title = manifest_payload.get("title") or (manifest_payload.get("adventure") or {}).get(
            "title"
        )
        tmpl = await _latest_imported_template(db, current_user.id, title)
        if tmpl:
            return JSONResponse(
                status_code=201,
                content={"adventure_id": tmpl.id, **import_notice(manifest_payload)},
            )

        return JSONResponse(
            status_code=201,
            content={
                "status": "success",
                "message": "Adventure imported successfully.",
                **import_notice(manifest_payload),
            },
        )
    except AdventureConflictError as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Adventure already exists",
                "conflict_info": {
                    "title": e.title,
                    "existing_version": e.existing_version,
                    "new_version": e.new_version,
                    "template_id": e.template_id,
                },
            },
        )
    except AgeRatingPolicyError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Import failed")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}") from e


@router.post("/import/session-bundle")
async def import_session_bundle(
    payload: dict[str, Any],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import a SESSION_BUNDLE payload (inline JSON) and restore template + session state."""
    if not payload or payload.get("type") != "SESSION_BUNDLE":
        raise HTTPException(status_code=400, detail="Invalid session bundle payload.")

    manifest_payload = dict(payload)
    if "format" not in manifest_payload:
        manifest_payload["format"] = "TaleWeaver"
    try:
        success = await AdventureTemplateImporter.import_adv_manifest(
            db,
            manifest_payload,
            owner_id=current_user.id,
            overwrite=False,
            allow_session=True,
        )
        if not success:
            raise HTTPException(status_code=400, detail="Session bundle import failed.")

        title = manifest_payload.get("adventure", {}).get("title")
        if title:
            res = await db.execute(
                select(AdventureTemplate)
                .where(
                    AdventureTemplate.owner_id == current_user.id, AdventureTemplate.title == title
                )
                .order_by(AdventureTemplate.created_at.desc())
                .limit(1)
            )
            tmpl = res.scalars().first()
            if tmpl:
                return {"status": "imported", "type": "SESSION", "adventure_id": tmpl.id}

        return {"status": "imported", "type": "SESSION", "adventure_id": None}
    except AdventureConflictError as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Adventure already exists",
                "conflict_info": {
                    "title": e.title,
                    "existing_version": e.existing_version,
                    "new_version": e.new_version,
                    "template_id": e.template_id,
                },
            },
        )
    except AgeRatingPolicyError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Session bundle import failed")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}") from e


@router.post("/import/adz")
async def import_adventure_adz(
    file: UploadFile = File(...),
    overwrite: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import an adventure as a portable .adz (ZIP) bundle."""
    try:
        content = await file.read()
        success = await AdventureTemplateImporter.import_adz(
            db, content, owner_id=current_user.id, overwrite=overwrite
        )
        if not success:
            raise HTTPException(
                status_code=400, detail="The ADZ file is invalid or could not be processed."
            )
        return {
            "status": "success",
            "message": "Adventure imported successfully.",
            **_adz_import_notice(content),
        }
    except AdventureConflictError as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Adventure already exists",
                "conflict_info": {
                    "title": e.title,
                    "existing_version": e.existing_version,
                    "new_version": e.new_version,
                    "template_id": e.template_id,
                },
            },
        )
    except AgeRatingPolicyError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("ADZ Import failed")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}") from e


@router.post("/import/adv")
async def import_adventure_adv(
    file: UploadFile = File(...),
    overwrite: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import an adventure as a pure .adv (JSON) manifest."""
    try:
        content = await file.read()
        payload = json.loads(content.decode("utf-8"))
        success = await AdventureTemplateImporter.import_adv_manifest(
            db, payload, owner_id=current_user.id, overwrite=overwrite
        )
        if not success:
            raise HTTPException(status_code=400, detail="The ADV manifest is invalid.")
        return {
            "status": "success",
            "message": "Adventure imported successfully.",
            **import_notice(payload),
        }
    except AdventureConflictError as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Adventure already exists",
                "conflict_info": {
                    "title": e.title,
                    "existing_version": e.existing_version,
                    "new_version": e.new_version,
                    "template_id": e.template_id,
                },
            },
        )
    except AgeRatingPolicyError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("ADV Import failed")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}") from e


@router.get("/generation-sayings", response_model=list[str])
async def get_generation_sayings(
    current_user: User = Depends(get_current_user),
):
    """Returns the list of humorous generation sayings."""
    from backend.core.generation_sayings import GenerationSayings

    return GenerationSayings.SAYINGS
