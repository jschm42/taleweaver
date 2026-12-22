"""Talewyrd arenas of the player (``/api/cards/arenas``).

* ``GET / POST /arenas`` and ``PUT / DELETE /arenas/{id}`` manage them.
* ``GET /arenas/defaults`` lists the arenas shipped with the server, ``POST /arenas/defaults/{key}``
  copies one into the player's own.
* ``POST /arenas/image/suggest-prompt`` writes or improves the image prompt (small model).
* ``POST /arenas/image/draft`` draws a 16:9 background as a draft.
* ``POST /arenas/image/upload`` crops an uploaded image to 16:9 and stores it as a draft.

Drafts share the card artwork's drafts folder, so ``POST /cards/art/discard`` deletes them.
Saving the arena with ``image_draft_url`` keeps one. A duel names its arena in ``arena_id``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_art_draft_api import draw_art_draft, write_art_prompt
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.core.ui_theme import UI_SKINS
from backend.engine.cards import arena_defaults, arenas
from backend.engine.cards.art import (
    MAX_PROMPT_CHARS,
    card_art_draft_dir,
    deck_art_dir,
    remove_card_art,
)
from backend.engine.cards.deck_cover import MAX_COVER_BYTES, CoverError, store_cover_upload
from backend.engine.music.catalog import MusicInputError
from backend.engine.music.library import visible_tracks
from backend.models.user import User
from backend.models.user_card_arena import UserCardArena
from backend.utils.image_drafts import adopt_image_draft, prune_image_drafts

router = APIRouter(prefix="/arenas")


def _known_style(value: str) -> str:
    if value not in UI_SKINS:
        raise ValueError("Unknown arena design.")
    return value


ArenaStyle = Annotated[str, AfterValidator(_known_style)]


class ArenaMusicChoice(BaseModel):
    kind: Literal["track", "playlist"]
    id: str = Field(min_length=1, max_length=36)


class ArenaWritePayload(BaseModel):
    name: str = Field(max_length=arenas.MAX_ARENA_NAME_CHARS)
    style: ArenaStyle = "classic"
    music: Optional[ArenaMusicChoice] = None
    image_prompt: str = Field(default="", max_length=MAX_PROMPT_CHARS)
    # A draft becomes the background; without one the stored image stays unless removed.
    image_draft_url: Optional[str] = Field(default=None, max_length=500)
    remove_image: bool = False


class ArenaImageSubject(BaseModel):
    """The parts of the unsaved arena the background is based on."""

    name: str = Field(default="", max_length=arenas.MAX_ARENA_NAME_CHARS)
    style: ArenaStyle = "classic"
    image_prompt: str = Field(default="", max_length=MAX_PROMPT_CHARS)

    def text(self) -> str:
        return arenas.arena_description(self.name.strip() or "Untitled arena", self.style)


class ArenaImageDraftPayload(ArenaImageSubject):
    image_style: Optional[str] = Field(default=None, max_length=200)
    quality: Literal["simple", "advanced"] = "simple"


async def owned_arena_or_404(db: AsyncSession, arena_id: str, user: User) -> UserCardArena:
    arena = await arenas.owned_arena(db, user.id, arena_id)
    if arena is None:
        raise HTTPException(status_code=404, detail="Arena not found.")
    return arena


async def _apply_music(
    db: AsyncSession, arena: UserCardArena, choice: Optional[ArenaMusicChoice]
) -> None:
    if choice is None:
        arena.music_kind = arena.music_id = None
        return
    tracks = await visible_tracks(db, arena.user_id)
    if await arenas.resolve_music(db, arena.user_id, choice.kind, choice.id, tracks) is None:
        raise HTTPException(status_code=400, detail=f"The chosen {choice.kind} no longer exists.")
    arena.music_kind = choice.kind
    arena.music_id = choice.id


def _apply_image(arena: UserCardArena, payload: ArenaWritePayload) -> Optional[str]:
    """Sets the background; returns the URL of the image the arena no longer uses."""
    previous = arena.image_url
    if payload.image_draft_url:
        url = adopt_image_draft(
            card_art_draft_dir(arena.user_id), payload.image_draft_url, deck_art_dir(arena.user_id)
        )
        if not url:
            raise HTTPException(
                status_code=400,
                detail="The chosen background no longer exists. Create a new one.",
            )
        arena.image_url = url
        return previous
    if payload.remove_image:
        arena.image_url = None
        return previous
    return None


async def _save(
    db: AsyncSession, arena: UserCardArena, payload: ArenaWritePayload
) -> dict[str, Any]:
    name = " ".join(payload.name.split())
    if not name:
        raise HTTPException(status_code=400, detail="An arena needs a name.")
    arena.name = name
    arena.style = payload.style
    arena.image_prompt = payload.image_prompt.strip() or None
    await _apply_music(db, arena, payload.music)
    replaced = _apply_image(arena, payload)
    db.add(arena)
    await db.commit()
    remove_card_art(arena.user_id, replaced)
    return await arenas.arena_card(db, arena, await visible_tracks(db, arena.user_id))


@router.get("")
async def list_arenas(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    tracks = await visible_tracks(db, current_user.id)
    rows = await arenas.list_arenas(db, current_user.id)
    return {"arenas": [await arenas.arena_card(db, row, tracks) for row in rows]}


async def _check_room(db: AsyncSession, user: User) -> None:
    if await arenas.count_arenas(db, user.id) >= arenas.MAX_ARENAS:
        raise HTTPException(
            status_code=400, detail=f"You can keep at most {arenas.MAX_ARENAS} arenas."
        )


@router.get("/defaults")
async def list_default_arenas(_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"arenas": await run_in_threadpool(arena_defaults.default_arena_cards)}


@router.post("/defaults/{key}", status_code=201)
async def import_default_arena(
    key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Copies a default arena, image and music included, into the player's own arenas."""
    # ``key`` is only looked up, never used as a path.
    default = arena_defaults.load_default_arenas().get(key)
    if default is None:
        raise HTTPException(status_code=404, detail="Default arena not found.")
    await _check_room(db, current_user)
    user_id = current_user.id
    try:
        arena = await arena_defaults.import_default_arena(db, default, user_id)
    except MusicInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await arenas.arena_card(db, arena, await visible_tracks(db, user_id))


@router.post("", status_code=201)
async def create_arena(
    payload: ArenaWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await _check_room(db, current_user)
    return await _save(db, UserCardArena(user_id=current_user.id), payload)


@router.put("/{arena_id}")
async def update_arena(
    arena_id: str,
    payload: ArenaWritePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await _save(db, await owned_arena_or_404(db, arena_id, current_user), payload)


@router.delete("/{arena_id}", status_code=204)
async def delete_arena(
    arena_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    arena = await owned_arena_or_404(db, arena_id, current_user)
    image_url = arena.image_url
    await arenas.delete_arena(db, arena)
    await db.commit()
    remove_card_art(current_user.id, image_url)


@router.post("/image/suggest-prompt")
async def suggest_arena_image_prompt(
    payload: ArenaImageSubject,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    prompt = await write_art_prompt(
        current_user,
        prompt=payload.image_prompt.strip(),
        name=payload.name.strip() or "Untitled arena",
        description=payload.text(),
        target_type="card duel arena background",
        format_note="wide 16:9 fantasy environment without people or cards",
    )
    return {"prompt": prompt}


@router.post("/image/draft")
async def draw_arena_image_draft(
    payload: ArenaImageDraftPayload,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    url = await draw_art_draft(
        current_user,
        arenas.arena_image_prompt(payload.image_prompt.strip() or payload.text()),
        style=payload.image_style,
        quality=payload.quality,
        entity_type="SCENE",
    )
    return {"image_url": url}


@router.post("/image/upload")
async def upload_arena_image_draft(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    folder = card_art_draft_dir(current_user.id)
    prune_image_drafts(folder)
    data = await file.read(MAX_COVER_BYTES + 1)
    try:
        url = await run_in_threadpool(store_cover_upload, folder, data, arenas.ARENA_IMAGE_SIZE)
    except CoverError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"image_url": url}
