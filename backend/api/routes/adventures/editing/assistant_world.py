"""The adventure as one flat list of rows the editor assistant can look up and print."""

from dataclasses import dataclass
from typing import Any, Optional

_NOISE_KEYS = frozenset(
    {
        "template_id",
        "session_id",
        "created_at",
        "updated_at",
        "image_url",
        "thumbnail_url",
        "image_variants",
        "image_seed",
        "map_x",
        "map_y",
        "original_manifest",
        "generation_logs",
        "generation_request",
        "generation_settings",
        "entity_type",
        "world_map_layout",
        "ui_theme",
    }
)
# Adventure columns that are shown as rows of their own or say nothing about the story.
_ADVENTURE_ROW_KEYS = {
    "quests": "quest",
    "sequences": "sequence",
    "world_sections": "section",
    "cutscenes": "cutscene",
    "scripts": "script",
    "awards": "award",
    "character_presets": "protagonist",
}
_ADVENTURE_FIELDS = (
    "title",
    "teaser",
    "language",
    "premise",
    "plot",
    "rules",
    "intro_text",
    "completed_condition",
    "gameover_condition",
    "completed_guard_expression",
    "gameover_guard_expression",
    "tts_director_notes",
    "rule_enforcement_mode",
    "clock_enabled",
    "time_per_turn",
    "sequence_progression_mode",
    "start_scene_id",
    "intro_cutscene_id",
    "win_cutscene_id",
    "game_over_cutscene_id",
    "npc_conversations",
    "game_over_rules",
    "dynamic_generation",
    "init_script",
    "time_config",
    "max_time_per_turn",
    "gm_time_control",
    "fast_travel_enabled",
    "features",
    "status_effects",
    "can_damage_npcs",
    "npcs_can_damage_protagonist",
    "max_memory_turns",
    "age_rating",
    "content_warnings",
)


@dataclass(frozen=True)
class WorldRow:
    """One element: scene, exit, NPC, object, quest, chapter, region, script, ..."""

    kind: str
    id: str
    name: str
    data: dict[str, Any]


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str | list | dict) and not value)


def _is_noise(key: str) -> bool:
    return key in _NOISE_KEYS or key.endswith("_image_url")


def compact(value: Any) -> Any:
    """``value`` without empty fields, images and database bookkeeping."""
    if isinstance(value, dict):
        cleaned = {k: compact(v) for k, v in value.items() if not _is_noise(str(k))}
        return {k: v for k, v in cleaned.items() if not _is_empty(v)}
    if isinstance(value, list):
        return [compact(v) for v in value]
    return value


def _compact_row(raw: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = compact(raw)
    metadata = data.pop("metadata_json", None)
    if isinstance(metadata, dict):
        # The editor payload repeats most metadata as flat fields; keep only the rest.
        data.update({k: v for k, v in metadata.items() if k not in raw})
    return data


def _row(kind: str, raw: dict[str, Any], position: int) -> WorldRow:
    name = raw.get("name") or raw.get("label") or raw.get("title") or ""
    row_id = str(raw.get("id") or raw.get("trigger") or position)
    return WorldRow(kind=kind, id=row_id, name=str(name), data=_compact_row(raw))


def _rows(kind: str, raw_rows: Any) -> list[WorldRow]:
    if not isinstance(raw_rows, list):
        return []
    return [_row(kind, raw, i) for i, raw in enumerate(raw_rows, 1) if isinstance(raw, dict)]


def world_rows(payload: Any) -> list[WorldRow]:
    """Every element of the editor payload; the adventure's own fields come first."""
    adventure = getattr(payload, "adventure", None) or {}
    fields = {key: adventure.get(key) for key in _ADVENTURE_FIELDS}
    tone = adventure.get("selected_tone")
    if isinstance(tone, dict):
        fields["tone"] = tone.get("name") or tone.get("id")
    title = str(adventure.get("title") or "")
    rows = [WorldRow("adventure", "ADVENTURE", title, compact(fields))]
    for kind, attribute in (
        ("scene", "scenes"),
        ("exit", "exits"),
        ("npc", "npcs"),
        ("object", "objects"),
    ):
        rows += _rows(kind, getattr(payload, attribute, None))
    for key, kind in _ADVENTURE_ROW_KEYS.items():
        rows += _rows(kind, adventure.get(key))
    return rows


def find_row(
    rows: list[WorldRow], kind: Optional[str], row_id: Optional[str]
) -> Optional[WorldRow]:
    """The row of an element; ``adventure`` needs no id."""
    if kind == "adventure":
        return rows[0]
    wanted = str(row_id or "").strip().upper()
    return next((r for r in rows if r.kind == kind and r.id.upper() == wanted), None)
