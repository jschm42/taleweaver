"""Which image a session shows for a scene: the day image or its variant for the time of day."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.features.rules import are_scene_variants_enabled
from backend.engine.rules.scene_image_variants import variant_overrides, variant_url
from backend.engine.sessions.session_adventure import load_session_adventure
from backend.engine.sessions.session_day_phase import session_day_phase
from backend.models.session_state import SessionState


@dataclass(frozen=True)
class SceneImagePicker:
    """Session view on scene images. The default picks every scene's day image."""

    enabled: bool = False
    phase: Optional[str] = None
    overrides: dict[str, str] = field(default_factory=dict)

    def url(self, scene_id: Any, image_url: Optional[str], variants: Any) -> Optional[str]:
        if not self.enabled:
            return image_url
        phase = self.overrides.get(str(scene_id or "").upper()) or self.phase
        return variant_url(image_url, variants, phase)


async def load_scene_image_picker(
    db: AsyncSession, state: Optional[SessionState]
) -> SceneImagePicker:
    adventure = await load_session_adventure(db, state)
    if state is None or adventure is None or not are_scene_variants_enabled(adventure):
        return SceneImagePicker()
    return SceneImagePicker(
        enabled=True,
        phase=session_day_phase(state, adventure),
        overrides=variant_overrides(state.entity_states),
    )
