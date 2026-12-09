"""The cut-scene the client shows next, as ``cutscene`` in ``GET /chat`` and the stream."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.characters.hero_text import fill_hero_cutscene
from backend.engine.cutscenes.queue import client_cutscene
from backend.models.session_state import SessionState


def cutscene_snapshot(state: SessionState, adventure: Any) -> Optional[dict[str, Any]]:
    """The cut-scene the client shows next, or None."""
    cutscene = client_cutscene(
        state.entity_states,
        getattr(adventure, "cutscenes", None),
        getattr(adventure, "audio_tracks", None),
        state.template_id,
    )
    return fill_hero_cutscene(cutscene, state.entity_states)
