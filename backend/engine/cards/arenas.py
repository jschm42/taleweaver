"""Talewyrd arenas: a board design, a background image and music, chosen for a duel.

The music is a track or a playlist of the player's "My music" (``engine/music``), named by id
and resolved on every read, so an arena whose music was deleted is simply silent.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.cards.art import MAX_PROMPT_CHARS
from backend.engine.music.library import track_card, visible_tracks
from backend.engine.music.playlists import playlist_card, visible_playlist
from backend.models.card_duel import CardDuel
from backend.models.user_card_arena import UserCardArena
from backend.models.user_music import UserMusicTrack

MAX_ARENAS = 50
MAX_ARENA_NAME_CHARS = 80
ARENA_IMAGE_SIZE = (1920, 1080)
ARENA_FORMAT_RULES = (
    "Wide 16:9 fantasy environment used as the backdrop of a card game board, calm evenly lit "
    "center, details towards the edges, no people in the foreground, no cards, no borders, "
    "no text, no numbers, no letters."
)

Tracks = dict[str, UserMusicTrack]


def arena_description(name: str, style: str) -> str:
    """What the background is about, from the arena's own fields."""
    text = f"Background of the card duel arena '{name}'"
    return text if style == "classic" else f"{text}. Visual mood: {style}"


def arena_image_prompt(subject: str) -> str:
    """A background-only 16:9 image prompt for ``subject``."""
    room = MAX_PROMPT_CHARS - len(ARENA_FORMAT_RULES) - 2
    return f"{subject.strip()[:room].rstrip('.')}. {ARENA_FORMAT_RULES}"


async def list_arenas(db: AsyncSession, user_id: str) -> list[UserCardArena]:
    rows = await db.execute(
        select(UserCardArena)
        .where(UserCardArena.user_id == user_id)
        .order_by(UserCardArena.created_at)
    )
    return list(rows.scalars())


async def count_arenas(db: AsyncSession, user_id: str) -> int:
    total = await db.scalar(
        select(func.count()).select_from(UserCardArena).where(UserCardArena.user_id == user_id)
    )
    return int(total or 0)


async def owned_arena(db: AsyncSession, user_id: str, arena_id: str) -> Optional[UserCardArena]:
    rows = await db.execute(
        select(UserCardArena).where(UserCardArena.id == arena_id, UserCardArena.user_id == user_id)
    )
    return rows.scalars().first()


async def resolve_music(
    db: AsyncSession, user_id: str, kind: Optional[str], music_id: Optional[str], tracks: Tracks
) -> Optional[dict[str, Any]]:
    """The tracks an arena plays, None when it is silent or its music no longer exists."""
    if kind == "track" and music_id in tracks:
        track = tracks[music_id]
        return {
            "kind": kind,
            "id": track.id,
            "name": track.title,
            "shuffle": False,
            "tracks": [track_card(track)],
        }
    if kind != "playlist" or not music_id:
        return None
    playlist = await visible_playlist(db, user_id, music_id)
    if playlist is None:
        return None
    card = playlist_card(playlist, tracks, with_tracks=True)
    return {
        "kind": kind,
        "id": playlist.id,
        "name": playlist.name,
        "shuffle": card["shuffle"],
        "tracks": card["tracks"],
    }


async def arena_card(db: AsyncSession, arena: UserCardArena, tracks: Tracks) -> dict[str, Any]:
    """An arena for the client; ``tracks`` are the player's ``visible_tracks``."""
    return {
        "id": arena.id,
        "name": arena.name,
        "style": arena.style,
        "image_url": arena.image_url,
        "image_prompt": arena.image_prompt or "",
        "music": await resolve_music(db, arena.user_id, arena.music_kind, arena.music_id, tracks),
    }


async def duel_arena(db: AsyncSession, duel: CardDuel) -> Optional[dict[str, Any]]:
    """The arena a duel is played in, None for a plain design or a deleted arena."""
    if not duel.arena_id:
        return None
    arena = await owned_arena(db, duel.user_id, duel.arena_id)
    if arena is None:
        return None
    return await arena_card(db, arena, await visible_tracks(db, duel.user_id))


async def delete_arena(db: AsyncSession, arena: UserCardArena) -> None:
    """Deletes the row; its duels go on in the plain design. The caller removes the image."""
    await db.execute(update(CardDuel).where(CardDuel.arena_id == arena.id).values(arena_id=None))
    await db.delete(arena)
