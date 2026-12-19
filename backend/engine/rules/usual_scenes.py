"""Where a movable NPC is normally found (``metadata_json["usual_scenes"]``).

A soft hint for the Game Master: the NPC stays around these scenes but may go elsewhere when the
story gives it a reason. The hard limit is the separate ``allowed_scenes`` column, which the NPC
movement guardrail enforces; ``usual_scenes`` is never enforced.
"""

from __future__ import annotations

from typing import Any

USUAL_SCENES_KEY = "usual_scenes"


def normalize_usual_scenes(raw: Any) -> list[str]:
    """Upper-case scene ids without blanks or duplicates, in the authored order."""
    if not isinstance(raw, list):
        return []
    ids = (str(entry).strip().upper() for entry in raw if isinstance(entry, str))
    return list(dict.fromkeys(scene_id for scene_id in ids if scene_id))


def usual_scenes(metadata: Any) -> list[str]:
    """The usual scenes of an NPC's ``metadata_json``; empty when none are set."""
    return normalize_usual_scenes(
        metadata.get(USUAL_SCENES_KEY) if isinstance(metadata, dict) else None
    )


def store_usual_scenes(metadata: dict[str, Any], raw: Any) -> None:
    """Writes the usual scenes into an NPC's ``metadata_json`` (removes the key when empty)."""
    scenes = normalize_usual_scenes(raw)
    if scenes:
        metadata[USUAL_SCENES_KEY] = scenes
    else:
        metadata.pop(USUAL_SCENES_KEY, None)
