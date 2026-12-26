"""A scene's images for other times of the day (``WorldScene.image_variants``).

``{"dawn": url, "dusk": url, "night": url}``; the scene's ``image_url`` is the day image and the
fallback for every missing variant. Scripts can fix a scene to one variant
(``tw.scene.set_image_variant``), kept in ``entity_states["__scene_images__"]``.
Spec: docs/specs/scene_image_variants.md.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Optional

from backend.engine.rules.day_phase import DAWN, DAY, DAY_PHASES, DUSK, NIGHT
from backend.utils.media_paths import is_image_url

VARIANT_PHASES = (DAWN, DUSK, NIGHT)
AUTO = "auto"
VARIANT_MODES = (AUTO, *DAY_PHASES)
SCENE_IMAGES_KEY = "__scene_images__"
MAX_URL = 500


def normalize_variants(raw: Any) -> Optional[dict[str, str]]:
    """The usable ``{phase: url}`` entries, or ``None`` when there are none."""
    if not isinstance(raw, dict):
        return None
    urls = {phase: raw.get(phase) for phase in VARIANT_PHASES}
    variants = {
        phase: url.strip()
        for phase, url in urls.items()
        if isinstance(url, str)
        and url.strip()
        and len(url) <= MAX_URL
        and is_image_url(url.strip())
    }
    return variants or None


def map_variants(raw: Any, map_url: Callable[[str], Optional[str]]) -> Optional[dict[str, str]]:
    """The variants with every URL replaced; entries mapped to nothing are dropped."""
    return normalize_variants(
        {phase: map_url(url) for phase, url in (normalize_variants(raw) or {}).items()}
    )


def variant_url(image_url: Optional[str], variants: Any, phase: Optional[str]) -> Optional[str]:
    """The scene's image in ``phase``; the day image when there is no variant."""
    return (normalize_variants(variants) or {}).get(phase or DAY) or image_url


# --- Script override -----------------------------------------------------------------------


def variant_overrides(entity_states: Any) -> dict[str, str]:
    """``{SCENE_ID: phase}`` that scripts fixed for this session."""
    store = entity_states.get(SCENE_IMAGES_KEY) if isinstance(entity_states, dict) else None
    if not isinstance(store, dict):
        return {}
    return {str(key): phase for key, phase in store.items() if phase in DAY_PHASES}


def apply_scene_image_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays ``ScriptChangeset.scene_image_ops`` in place (every changeset applier)."""
    valid = [op for op in ops or [] if isinstance(op, dict) and op.get("variant") in VARIANT_MODES]
    if not valid:
        return
    store = variant_overrides(entity_states)
    for op in valid:
        key = str(op.get("scene_id") or "").upper()
        if op["variant"] == AUTO:
            store.pop(key, None)
        elif key:
            store[key] = op["variant"]
    entity_states[SCENE_IMAGES_KEY] = store
