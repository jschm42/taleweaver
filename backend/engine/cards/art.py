"""Card art storage paths, prompt building, and background job state registry."""

from __future__ import annotations

import os
import secrets
import shutil
import uuid
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.engine.cards.models import CardDefinition, CardKind
from backend.utils.image_drafts import drafts_folder, thumb_of
from backend.utils.image_files import local_image_file
from backend.utils.path_security import (
    assert_within_data_dir,
    local_path_to_data_url,
    safe_data_path,
    sanitize_path_component,
)

MAX_PROMPT_CHARS = 1500
MAX_REMEMBERED_JOBS = 100
ART_FORMAT_RULES = (
    "Vertical 2:3 fantasy illustration, one large clear subject, "
    "uncluttered scenery behind it, no border, no card frame."
)
# What a card without an own prompt shows; a kind like "seal" would be drawn as the animal.
_KIND_MOTIFS = {
    CardKind.FIGHTER: "a single fantasy fighter or creature",
    CardKind.TRICK: "a single burst of magic",
    CardKind.SEAL: "a single glowing magic sigil",
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def deck_art_dir(user_id: str) -> str:
    """Return the validated DATA_DIR folder for a user's generated card artwork."""
    safe_user = sanitize_path_component(user_id)
    if not safe_user:
        raise ValueError("Invalid user identifier.")
    folder = safe_data_path("decks", safe_user)
    os.makedirs(folder, exist_ok=True)
    return folder


def card_art_draft_dir(user_id: str) -> str:
    """Folder of artwork drafts the user has not kept yet."""
    return drafts_folder(deck_art_dir(user_id))


def remove_card_art(user_id: str, url: Optional[str]) -> None:
    """Delete a replaced card artwork file, strictly inside the user's own decks folder."""
    path = local_image_file(url)
    if not path:
        return
    folder = os.path.realpath(deck_art_dir(user_id))
    real_path = os.path.realpath(path)
    if os.path.dirname(real_path) != folder:
        return
    for file in (real_path, thumb_of(real_path)):
        if os.path.isfile(file):
            os.remove(file)


def copy_card_art(user_id: str, url: Optional[str]) -> Optional[str]:
    """A second file of the same picture, so a copy keeps it when the original goes."""
    path = local_image_file(url)
    if not path:
        return None
    ext = os.path.splitext(path)[1].lower()
    target = assert_within_data_dir(os.path.join(deck_art_dir(user_id), f"{uuid.uuid4().hex}{ext}"))
    for source, copy in ((path, target), (thumb_of(path), thumb_of(target))):
        if os.path.isfile(source):
            shutil.copyfile(source, copy)
    return local_path_to_data_url(target)


def card_motif(kind: CardKind) -> str:
    """What a card of ``kind`` shows, in words an image model understands."""
    return _KIND_MOTIFS[kind]


def card_art_prompt(card: CardDefinition) -> str:
    """The 2:3 artwork prompt of a card; the media engine adds that there is no text in it."""
    if card.image_prompt and card.image_prompt.strip():
        subject = card.image_prompt.strip()[: MAX_PROMPT_CHARS - len(ART_FORMAT_RULES) - 2]
        return f"{subject.rstrip('.')}. {ART_FORMAT_RULES}"
    parts = [f"{card.name}, {card_motif(card.kind)}"]
    if card.flavor.strip():
        parts.append(card.flavor.strip().rstrip("."))
    parts.append(ART_FORMAT_RULES)
    return ". ".join(parts)[:MAX_PROMPT_CHARS]


class CardArtItemResult(BaseModel):
    card_id: str
    card_name: str
    status: Literal["generated", "skipped", "failed"]
    image_url: Optional[str] = None
    error: Optional[str] = None


class DeckArtJobState(BaseModel):
    job_id: str
    user_id: str
    deck_id: str
    status: Literal["running", "completed", "failed", "cancelled"]
    total: int
    completed: int = 0
    skipped: int = 0
    failed: int = 0
    current_card_id: Optional[str] = None
    current_card_name: Optional[str] = None
    results: list[CardArtItemResult] = Field(default_factory=list)
    error: Optional[str] = None
    started_at: str
    finished_at: Optional[str] = None


class DeckArtJobRegistry:
    """Bounded in-memory registry tracking active and recent deck artwork generation jobs."""

    def __init__(self, max_remembered: int = MAX_REMEMBERED_JOBS) -> None:
        self._max_remembered = max_remembered
        self._jobs: OrderedDict[str, DeckArtJobState] = OrderedDict()
        self._cancelled: set[str] = set()

    def create(self, user_id: str, deck_id: str, total: int) -> DeckArtJobState:
        job_id = secrets.token_hex(8)
        job = DeckArtJobState(
            job_id=job_id,
            user_id=user_id,
            deck_id=deck_id,
            status="running",
            total=total,
            started_at=_now_iso(),
        )
        self._jobs[job_id] = job
        self._prune()
        return job

    def get(self, job_id: str) -> Optional[DeckArtJobState]:
        return self._jobs.get(job_id)

    def running_for_deck(self, user_id: str, deck_id: str) -> Optional[DeckArtJobState]:
        for job in reversed(self._jobs.values()):
            if job.user_id == user_id and job.deck_id == deck_id and job.status == "running":
                return job
        return None

    def latest_for_deck(self, user_id: str, deck_id: str) -> Optional[DeckArtJobState]:
        for job in reversed(self._jobs.values()):
            if job.user_id == user_id and job.deck_id == deck_id:
                return job
        return None

    def request_cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status != "running":
            return False
        self._cancelled.add(job_id)
        return True

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancelled

    def clear_cancel(self, job_id: str) -> None:
        self._cancelled.discard(job_id)

    def finish(
        self,
        job_id: str,
        status: Literal["completed", "failed", "cancelled"],
        error: Optional[str] = None,
    ) -> Optional[DeckArtJobState]:
        job = self._jobs.get(job_id)
        if not job:
            return None
        job.status = status
        job.current_card_id = None
        job.current_card_name = None
        job.error = error
        job.finished_at = _now_iso()
        self._cancelled.discard(job_id)
        return job

    def _prune(self) -> None:
        while len(self._jobs) > self._max_remembered:
            oldest_id, oldest = next(iter(self._jobs.items()))
            if oldest.status == "running":
                break
            self._jobs.pop(oldest_id)
            self._cancelled.discard(oldest_id)
