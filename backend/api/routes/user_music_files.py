"""Audio files players upload to "My music" (docs/specs/player_music.md).

``POST /api/music/uploads`` stores a file as a new track of the current player. The file is
served by ``GET /api/music/files/{track_id}`` only with a valid signed link (``exp``, ``sig``)
from a track card, because the ``<audio>`` element cannot send the Bearer token; the ``/data``
mount refuses the upload folder.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.user_music import bad_input
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.music.catalog import MAX_TITLE_CHARS, MusicInputError, clean_text
from backend.engine.music.library import ensure_track_room, track_card
from backend.engine.music.uploads import (
    check_audio_upload,
    file_path,
    link_is_valid,
    max_file_bytes,
    media_type,
    quota_bytes,
    store_upload,
    uploads_enabled,
)
from backend.models.user import User
from backend.models.user_music import UserMusicTrack

router = APIRouter(prefix="/music", tags=["Music"])

_READ_LIMIT_SLACK = 1024


async def _used_bytes(db: AsyncSession, user_id: str) -> int:
    total = await db.scalar(
        select(func.coalesce(func.sum(UserMusicTrack.file_size), 0)).where(
            UserMusicTrack.user_id == user_id
        )
    )
    return int(total or 0)


def _title_from(name: str) -> str:
    stem = os.path.splitext(os.path.basename(name or ""))[0].replace("_", " ")
    return clean_text(stem, MAX_TITLE_CHARS) or "Uploaded track"


@router.post("/uploads")
async def upload_track(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    artist: Optional[str] = Form(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not uploads_enabled():
        raise HTTPException(status_code=403, detail="This server does not accept music uploads.")
    data = await file.read(max_file_bytes() + _READ_LIMIT_SLACK)
    try:
        await ensure_track_room(db, current_user.id)
        extension = check_audio_upload(file.filename or "", data)
        if await _used_bytes(db, current_user.id) + len(data) > quota_bytes():
            raise MusicInputError("Your upload space is full. Delete uploaded tracks first.")
    except MusicInputError as error:
        raise bad_input(error) from error
    track = UserMusicTrack(
        user_id=current_user.id,
        kind="upload",
        title=clean_text(title, MAX_TITLE_CHARS) or _title_from(file.filename or ""),
        artist=clean_text(artist, MAX_TITLE_CHARS),
        file_size=len(data),
    )
    track.file_name = store_upload(current_user.id, extension, data)
    db.add(track)
    await db.commit()
    return track_card(track)


@router.get("/files/{track_id}")
async def play_uploaded_track(
    track_id: str,
    exp: int = Query(...),
    sig: str = Query(..., max_length=128),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """The uploaded file behind a signed link; 404 for anything else (no hint why)."""
    if not link_is_valid(track_id, exp, sig):
        raise HTTPException(status_code=404, detail="Not found.")
    track = await db.get(UserMusicTrack, track_id)
    if track is None or track.kind != "upload" or not track.user_id or not track.file_name:
        raise HTTPException(status_code=404, detail="Not found.")
    try:
        path = file_path(track.user_id, track.file_name)
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Not found.") from error
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(
        path,
        media_type=media_type(track.file_name),
        headers={"Cache-Control": "private, max-age=3600"},
    )
