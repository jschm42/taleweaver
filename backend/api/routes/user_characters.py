"""The player's character library (docs/specs/selectable_protagonists.md, section 6).

Every endpoint works on the current user's characters only; another user's id answers 404.
The client never sets the portrait URL: it changes through the portrait endpoints
(``user_character_portrait.py``) and the ``.twe`` import.
"""

from __future__ import annotations

import io
import re
from typing import Any

import uuid6
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes import (
    user_character_generate,
    user_character_portrait,
    user_character_portrait_prompt,
)
from backend.api.routes.user_character_access import owned_character
from backend.api.routes.user_character_skills import check_skills
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.adventures.entity_bundle import (
    BUNDLE_EXTENSION,
    MAX_BUNDLE_BYTES,
    EntityBundle,
    EntityBundleError,
    pack_entity_bundle,
    unpack_entity_bundle,
)
from backend.engine.characters import default_characters
from backend.engine.characters.library import (
    BUNDLE_KIND,
    MAX_LIBRARY_CHARACTERS,
    PortraitError,
    bundle_entity,
    library_card,
    library_sheet,
    read_portrait,
    remove_portrait,
    sheet_from_bundle,
    store_portrait,
)
from backend.models.user import User
from backend.models.user_character import UserCharacter

router = APIRouter(prefix="/characters", tags=["Characters"])
router.include_router(user_character_portrait.router)
router.include_router(user_character_generate.router)
router.include_router(user_character_portrait_prompt.router)

_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")


class CharacterWrite(BaseModel):
    sheet: dict[str, Any]


async def _ensure_room(db: AsyncSession, user: User) -> None:
    count = await db.scalar(
        select(func.count()).select_from(UserCharacter).where(UserCharacter.user_id == user.id)
    )
    if (count or 0) >= MAX_LIBRARY_CHARACTERS:
        raise HTTPException(
            status_code=400,
            detail=f"Your library holds at most {MAX_LIBRARY_CHARACTERS} characters.",
        )


def _new_sheet(raw: dict[str, Any], character_id: str) -> dict[str, Any]:
    sheet = library_sheet({**raw, "profile_image": None}, character_id)
    if not sheet:
        raise HTTPException(status_code=400, detail="A character needs a name.")
    check_skills(sheet)
    return sheet


@router.get("")
async def list_characters(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    result = await db.execute(
        select(UserCharacter)
        .where(UserCharacter.user_id == current_user.id)
        .order_by(UserCharacter.updated_at.desc())
    )
    return [library_card(character) for character in result.scalars()]


@router.post("", status_code=201)
async def create_character(
    payload: CharacterWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _ensure_room(db, current_user)
    character_id = str(uuid6.uuid7())
    character = UserCharacter(
        id=character_id, user_id=current_user.id, sheet=_new_sheet(payload.sheet, character_id)
    )
    db.add(character)
    await db.commit()
    await db.refresh(character)
    return library_card(character)


@router.get("/defaults")
async def list_default_characters(_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"characters": await run_in_threadpool(default_characters.default_character_cards)}


@router.post("/defaults/{key}", status_code=201)
async def import_default_character(
    key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    default = default_characters.load_default_characters().get(key)
    if default is None:
        raise HTTPException(status_code=404, detail="Default character not found.")
    await _ensure_room(db, current_user)
    character = await default_characters.import_default_character(db, default, current_user.id)
    return library_card(character)


@router.get("/{character_id}")
async def get_character(
    character_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return library_card(await owned_character(db, character_id, current_user))


@router.put("/{character_id}")
async def update_character(
    character_id: str,
    payload: CharacterWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    character = await owned_character(db, character_id, current_user)
    portrait = (character.sheet or {}).get("profile_image")
    sheet = library_sheet({**payload.sheet, "profile_image": portrait}, character.id)
    if not sheet:
        raise HTTPException(status_code=400, detail="A character needs a name.")
    check_skills(sheet)
    character.sheet = sheet
    await db.commit()
    await db.refresh(character)
    return library_card(character)


@router.delete("/{character_id}", status_code=204)
async def delete_character(
    character_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    character = await owned_character(db, character_id, current_user)
    remove_portrait(current_user.id, (character.sheet or {}).get("profile_image"))
    await db.delete(character)
    await db.commit()


@router.post("/{character_id}/duplicate", status_code=201)
async def duplicate_character(
    character_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    original = await owned_character(db, character_id, current_user)
    await _ensure_room(db, current_user)
    copy_id = str(uuid6.uuid7())
    name = f"{(original.sheet or {}).get('name') or 'Hero'} (copy)"
    sheet = _new_sheet({**(original.sheet or {}), "name": name}, copy_id)
    image, ext = read_portrait((original.sheet or {}).get("profile_image"))
    if image and ext:
        sheet["profile_image"] = store_portrait(current_user.id, image, ext)
    copy = UserCharacter(
        id=copy_id, user_id=current_user.id, sheet=sheet, image_style=original.image_style
    )
    db.add(copy)
    await db.commit()
    await db.refresh(copy)
    return library_card(copy)


@router.get("/{character_id}/export")
async def export_character(
    character_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    character = await owned_character(db, character_id, current_user)
    sheet = character.sheet or {}
    image, ext = read_portrait(sheet.get("profile_image"))
    data = pack_entity_bundle(EntityBundle(BUNDLE_KIND, bundle_entity(sheet), image, ext))
    label = _FILENAME_UNSAFE.sub("_", str(sheet.get("name") or "")).strip("_")[:60] or "hero"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="character_{label}.{BUNDLE_EXTENSION}"'
        },
    )


@router.post("/import", status_code=201)
async def import_character(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _ensure_room(db, current_user)
    data = await file.read(MAX_BUNDLE_BYTES + 1)
    character_id = str(uuid6.uuid7())
    try:
        bundle = unpack_entity_bundle(data)
        sheet, warnings = sheet_from_bundle(bundle, character_id)
        if bundle.image_bytes and bundle.image_ext:
            sheet["profile_image"] = store_portrait(
                current_user.id, bundle.image_bytes, bundle.image_ext
            )
    except (EntityBundleError, PortraitError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    character = UserCharacter(id=character_id, user_id=current_user.id, sheet=sheet)
    db.add(character)
    await db.commit()
    await db.refresh(character)
    return {**library_card(character), "warnings": warnings}
