"""Editor endpoint for the adventure's characters.

``PUT .../editor/heroes {presets, selection}`` stores the characters (full sheets) and the
selection settings (each part optional, normalized) and mirrors them into
``original_manifest``; the items the characters start with are moved to ``INVENTORY``
(``roster_item_sync``); an adventure of the old hero model becomes a roster on its first save.
Character portraits use the protagonist visual endpoints with the character id as target.
Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.adventures.editing.roster_item_sync import (
    carried_item_ids,
    sync_roster_items,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.audio.elevenlabs_voices import storable_voice_or_none
from backend.engine.characters.roster import ensure_roster
from backend.engine.characters.storage import store_roster
from backend.models.user import User

router = APIRouter(tags=["Editor"])


class HeroCastUpdate(BaseModel):
    presets: Optional[list[dict[str, Any]]] = None
    selection: Optional[dict[str, Any]] = None


def _with_stored_voices(presets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {**preset, "voice": storable_voice_or_none(preset.get("voice"))}
        for preset in presets
        if isinstance(preset, dict)
    ]


@router.put("/{template_id}/editor/heroes")
async def update_hero_cast(
    template_id: str,
    payload: HeroCastUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adventure = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    presets = _with_stored_voices(payload.presets) if payload.presets is not None else None
    await ensure_roster(db, adventure)
    previous_ids = carried_item_ids(adventure)
    section = store_roster(adventure, presets, payload.selection)
    await sync_roster_items(db, adventure, previous_ids)
    await db.commit()
    return section
