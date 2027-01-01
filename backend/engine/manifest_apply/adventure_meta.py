"""Adventure-level manifest data: quests, awards, sequences, narrative, timing and cover."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Optional

from sqlalchemy import select

from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.core.content_rules import normalize_content_guidelines
from backend.core.ui_theme import normalize_ui_theme
from backend.engine.adventures.premise import manifest_premise
from backend.engine.audio.audio_library import normalize_tracks, title_track_or_none
from backend.engine.conversations.settings import normalize_conversation_settings
from backend.engine.cutscenes.library import cutscene_ref_or_none
from backend.engine.cutscenes.transfer import merged_cutscenes
from backend.engine.features.settings import normalize_features
from backend.engine.manifest_apply.assets import is_usable_image_url, resolve_source_asset_image
from backend.engine.manifest_apply.context import ApplyContext, generator_module
from backend.engine.manifest_apply.visuals import publish_status, t2i_config
from backend.engine.media.image_prompt_context import clean_appearance
from backend.engine.rules.resting import RESTING_KEY
from backend.engine.rules.sequence_walkthrough import apply_legacy_walkthrough
from backend.engine.rules.status_effects import normalize_status_effects
from backend.engine.sessions.active_sequence import (
    activate_sequence,
    defaults_to_first,
    ordered_sequences,
)
from backend.engine.world.sections import ensure_sections, manifest_sections
from backend.models.adventure_template import AdventureTemplate

logger = logging.getLogger(__name__)

_HARD_RULE_FIELDS = ("required_item_id", "required_scene_id", "required_defeated_npc_id")
_EMPTY_TOKENS = {"NONE", "NULL", "UNDEFINED", "N/A", "FALSE"}

# Narrative fields keep the stored value when the manifest has none.
_NARRATIVE_FIELDS = (
    "teaser",
    "cover_appearance",
    "plot",
    "rules",
    "intro_text",
    "completed_condition",
    "gameover_condition",
    "completed_guard_expression",
    "gameover_guard_expression",
    "tts_director_notes",
    "creator",
    "copyright",
    "license",
    "license_url",
    "trailer_url",
)

# (manifest key, converter, apply only when truthy instead of when not None)
_RUNTIME_SETTINGS: tuple[tuple[str, Optional[Callable[[Any], Any]], bool], ...] = (
    ("time_per_turn", int, False),
    ("pacing_minutes", int, False),
    ("max_time_per_turn", int, False),
    ("gm_time_control", bool, False),
    ("max_memory_turns", int, False),
    ("clock_enabled", bool, False),
    ("time_system", None, True),
    ("time_config", None, True),
    ("starting_timestamp", None, False),
    ("allow_dynamic_items", None, False),
    ("can_damage_npcs", None, False),
    ("npcs_can_damage_protagonist", None, False),
    ("game_over_rules", None, False),
    ("npc_conversations", normalize_conversation_settings, False),
    ("features", normalize_features, False),
    ("audio_enabled", bool, False),
    ("fast_travel_enabled", bool, False),
    ("selected_image_styles", None, True),
    ("selected_tone", None, True),
    ("sequence_progression_mode", None, True),
)

_SESSION_SYNC_FIELDS = (
    "plot",
    "rules",
    "completed_condition",
    "gameover_condition",
    "completed_guard_expression",
    "gameover_guard_expression",
    "tts_director_notes",
    "time_system",
    "time_config",
    "selected_image_styles",
    "selected_tone",
)

# Applied after NPCs are persisted: (attribute, default; None = keep current value).
# Template flags keep their stored value when the manifest omits them: the .adz importer
# passes a reduced world manifest, and a hard default would silently reset the flag.
_FINAL_FIELDS: tuple[tuple[str, Any], ...] = (
    ("teaser", ""),
    ("rules", ""),
    ("language", None),
    ("creator", None),
    ("copyright", None),
    ("license", None),
    ("license_url", None),
    ("trailer_url", None),
    ("banner_text", None),
)

# Template flags: (attribute, default used only when the template holds no value yet).
_FINAL_FLAGS: tuple[tuple[str, bool], ...] = (
    ("is_adventure_generator", False),
    ("can_damage_npcs", True),
    ("npcs_can_damage_protagonist", True),
)


def adventure_field(manifest: dict[str, Any], key: str, default: Any = None) -> Any:
    """Reads ``adventure.<key>`` (standard ADV layout) with a top-level fallback."""
    block = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else {}
    if block.get(key) is not None:
        return block[key]
    if manifest.get(key) is not None:
        return manifest[key]
    return default


def _clean_sequence(seq: Any) -> Any:
    if not isinstance(seq, dict):
        return seq
    cleaned = dict(seq)
    for hard_field in _HARD_RULE_FIELDS:
        value = str(cleaned.get(hard_field) or "").replace("##", "").strip()
        cleaned[hard_field] = "" if value.upper() in _EMPTY_TOKENS else value.upper()
    act_val = str(cleaned.get("activation_scene_id") or "").replace("##", "").strip()
    cleaned["activation_scene_id"] = "" if act_val.upper() in _EMPTY_TOKENS else act_val.upper()
    return cleaned


def _apply_quests_awards_sequences(
    ctx: ApplyContext, adventure: AdventureTemplate
) -> tuple[list, list]:
    chat_mode = adventure.rule_enforcement_mode == "chat"
    quests = [] if chat_mode else (ctx.manifest.get("quests") or [])
    awards = [] if chat_mode else (ctx.manifest.get("awards") or [])
    for quest in quests:
        quest.setdefault("status", "open")
    for award in awards:
        award.setdefault("is_earned", False)
    adventure.quests = quests  # type: ignore[assignment]
    adventure.awards = awards  # type: ignore[assignment]
    if ctx.manifest.get("sequences"):
        adventure.sequences = [_clean_sequence(s) for s in ctx.manifest["sequences"]]  # type: ignore[assignment]
    return quests, awards


def _apply_audio_tracks(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    """Merge the manifest's audio library: known ids keep their audio, new ones are added."""
    raw = adventure_field(ctx.manifest, "audio_tracks") or adventure_field(
        ctx.manifest, "music_tracks"
    )
    incoming = normalize_tracks(raw, ctx.template_id)
    if not incoming:
        return
    current = {t["id"]: t for t in normalize_tracks(adventure.audio_tracks, ctx.template_id)}
    for track in incoming:
        existing = current.get(track["id"])
        keep_audio = existing and existing.get("url") and not track.get("url")
        current[track["id"]] = (
            {**track, "url": existing["url"], "source": existing["source"]} if keep_audio else track
        )
    adventure.audio_tracks = list(current.values())  # type: ignore[assignment]
    title = title_track_or_none(
        adventure_field(ctx.manifest, "title_track_id"), adventure.audio_tracks
    )
    if title:
        adventure.title_track_id = title  # type: ignore[assignment]


def _apply_sections(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    """World sections (regions); a manifest without them keeps the stored list. There is always
    at least one built region: the default region named after the adventure is added."""
    raw = manifest_sections(ctx.manifest)
    sections = ensure_sections(adventure.world_sections if raw is None else raw, adventure.title)
    adventure.world_sections = sections  # type: ignore[assignment]
    ctx.manifest["sections"] = sections


def _apply_narrative(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    for key in _NARRATIVE_FIELDS:
        setattr(adventure, key, adventure_field(ctx.manifest, key) or getattr(adventure, key))
    _apply_audio_tracks(ctx, adventure)
    adventure.cutscenes = merged_cutscenes(  # type: ignore[assignment]
        adventure.cutscenes, adventure_field(ctx.manifest, "cutscenes")
    )
    for field in ("intro_cutscene_id", "win_cutscene_id", "game_over_cutscene_id"):
        ref = cutscene_ref_or_none(adventure_field(ctx.manifest, field), adventure.cutscenes)
        if ref:
            setattr(adventure, field, ref)
    _apply_sections(ctx, adventure)
    raw_age = adventure_field(ctx.manifest, "age_rating")
    if raw_age is not None:
        normalized_age = normalize_age_rating(raw_age, strict=False)
        if normalized_age is not None:
            adventure.age_rating = normalized_age  # type: ignore[assignment]
    raw_warnings = adventure_field(ctx.manifest, "content_warnings")
    if raw_warnings is not None:
        adventure.content_warnings = normalize_content_warnings(raw_warnings, strict=False)  # type: ignore[assignment]
    raw_guidelines = adventure_field(ctx.manifest, "content_guidelines")
    if raw_guidelines is not None:
        adventure.content_guidelines = normalize_content_guidelines(raw_guidelines)  # type: ignore[assignment]
    adventure.cover_appearance = clean_appearance(adventure.cover_appearance)  # type: ignore[assignment]

    # Legacy manifests with a walkthrough but no sequences get a single main sequence.
    apply_legacy_walkthrough(adventure, adventure_field(ctx.manifest, "walkthrough"))


def _apply_resting(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    """The World-Builder's ``resting`` block lives in the time settings."""
    resting = adventure_field(ctx.manifest, RESTING_KEY)
    if isinstance(resting, dict):
        adventure.time_config = {**(adventure.time_config or {}), RESTING_KEY: resting}  # type: ignore[assignment]


def _apply_runtime_settings(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    for key, convert, truthy_only in _RUNTIME_SETTINGS:
        value = adventure_field(ctx.manifest, key)
        if (truthy_only and not value) or value is None:
            continue
        setattr(adventure, key, convert(value) if convert else value)

    _apply_resting(ctx, adventure)

    time_cfg = adventure.time_config if isinstance(adventure.time_config, dict) else {}
    ticks_per_turn = adventure_field(ctx.manifest, "ticks_per_turn")
    if ticks_per_turn is None:
        ticks_per_turn = time_cfg.get("ticks_per_turn")
    if ticks_per_turn is not None:
        adventure.time_per_turn = int(ticks_per_turn)  # type: ignore[assignment]

    max_ticks_per_turn = adventure_field(ctx.manifest, "max_ticks_per_turn")
    if max_ticks_per_turn is None:
        max_ticks_per_turn = time_cfg.get("max_ticks_per_turn")
    if max_ticks_per_turn is not None:
        adventure.max_time_per_turn = int(max_ticks_per_turn)  # type: ignore[assignment]

    ui_theme = adventure_field(ctx.manifest, "ui_theme")
    if ui_theme is not None:
        adventure.ui_theme = normalize_ui_theme(ui_theme)  # type: ignore[assignment]

    start_time = ctx.manifest.get("start_time")
    if not start_time:
        return
    try:
        hours, minutes = map(int, str(start_time).split(":"))
    except ValueError:
        logger.warning("Ignoring invalid start_time %r for %s", start_time, ctx.template_id)
        return
    adventure.starting_timestamp = hours * 60 + minutes  # type: ignore[assignment]


async def _sync_sessions(ctx: ApplyContext, adventure: AdventureTemplate, quests: list) -> None:
    from backend.models.session_state import SessionState

    res = await ctx.db.execute(
        select(SessionState).where(SessionState.template_id == ctx.template_id)
    )
    sequences = ordered_sequences(adventure)
    for state in res.scalars().all():
        if not state.quests:
            state.quests = quests
        if not state.active_sequence_id and sequences and defaults_to_first(adventure, state):
            activate_sequence(state, sequences[0].get("id"), sequences[0].get("order", 1))
        for key in _SESSION_SYNC_FIELDS:
            setattr(state, key, getattr(adventure, key))


async def _create_cover(
    ctx: ApplyContext, adventure: AdventureTemplate
) -> tuple[Optional[str], bool]:
    """Returns (cover_url, reused) for a reused source cover or a freshly generated one."""
    from backend.engine.media.media_engine import MediaEngine

    requested = ctx.manifest.get("cover_source_asset_id")
    reused = (
        resolve_source_asset_image(ctx.source_assets, ctx.template_id, "cover", requested)
        if requested == "COVER"
        else None
    )
    if reused:
        await generator_module()._log_reused_asset(ctx.db, adventure, "Adventure Cover", reused)
        return reused, True
    ctx.image_counters["attempts"] += 1
    user_config, api_keys = t2i_config(ctx)
    cover_url = await MediaEngine.generate_adventure_cover(
        title=adventure.title,
        original_prompt=adventure.teaser or adventure.original_prompt,
        adventure_id=ctx.template_id,
        user_config=user_config,
        api_keys=api_keys,
        style_instruction=ctx.style_instruction,
        appearance=adventure.cover_appearance,
    )
    return cover_url, False


async def _ensure_cover(ctx: ApplyContext) -> None:
    adventure = ctx.adventure
    if not adventure or not ctx.user or not ctx.any_image_generation:
        return
    if is_usable_image_url(adventure.image_url):
        return
    wg = generator_module()
    await publish_status(ctx, "Painting Adventure Cover...")
    try:
        cover_url, reused = await _create_cover(ctx, adventure)
        if not cover_url:
            return
        ctx.image_counters["successes"] += 1
        adventure.image_url = cover_url  # type: ignore[assignment]
        if not reused:
            prompt = adventure.teaser or adventure.original_prompt
            await wg._log_image_generation(ctx.db, adventure, prompt, cover_url)
        await ctx.commit_and_refresh(refresh_user=False)
    except Exception as exc:
        if wg.is_image_moderation_error(exc):
            ctx.image_counters["moderation"] += 1
        logger.warning("Failed to generate adventure cover for %s: %s", ctx.template_id, exc)


def _apply_status_effects(ctx: ApplyContext, adventure: AdventureTemplate) -> None:
    raw = ctx.manifest.get("status_effects")
    if raw is None:
        raw = adventure_field(ctx.manifest, "status_effects")
    if raw is not None:
        normalized = normalize_status_effects(raw)
        adventure.status_effects = normalized  # type: ignore[assignment]
        ctx.manifest["status_effects"] = normalized
        return
    if adventure.status_effects is None:
        adventure.status_effects = []  # type: ignore[assignment]


async def apply_adventure_meta(ctx: ApplyContext) -> None:
    """Syncs adventure-level fields to the template and to running sessions, then the cover."""
    adventure = ctx.adventure
    if not adventure:
        return
    quests, _awards = _apply_quests_awards_sequences(ctx, adventure)
    _apply_status_effects(ctx, adventure)
    _apply_narrative(ctx, adventure)
    _apply_runtime_settings(ctx, adventure)
    await _sync_sessions(ctx, adventure, quests)
    await ctx.commit_and_refresh()
    await _ensure_cover(ctx)
    await ctx.db.flush()


def _apply_premise(ctx: ApplyContext, adventure: Any) -> None:
    """Takes the manifest's premise when it has one; a manifest without one (older files) keeps
    the stored premise."""
    adv_block = ctx.manifest.get("adventure") if isinstance(ctx.manifest, dict) else None
    manifest_value = manifest_premise(adv_block, ctx.manifest)
    if manifest_value:
        adventure.premise = manifest_value


def apply_final_adventure_fields(ctx: ApplyContext) -> None:
    """Writes the remaining adventure fields and stores the manifest as the template source."""
    adventure = ctx.adventure
    if not adventure:
        return
    for key, default in _FINAL_FIELDS:
        fallback = getattr(adventure, key) if default is None else default
        setattr(adventure, key, adventure_field(ctx.manifest, key, fallback))
    for key, default in _FINAL_FLAGS:
        current = getattr(adventure, key)
        fallback = default if current is None else current
        setattr(adventure, key, bool(adventure_field(ctx.manifest, key, fallback)))
    adventure.original_prompt = adventure_field(  # type: ignore[assignment]
        ctx.manifest, "original_prompt", adventure.original_prompt or ""
    )
    _apply_premise(ctx, adventure)
    adventure.scripts_generation_enabled = adventure_field(  # type: ignore[assignment]
        ctx.manifest,
        "scripts_generation_enabled",
        getattr(adventure, "scripts_generation_enabled", False),
    )
    adventure.is_ready = False  # type: ignore[assignment]
    # Lives in the stored manifest only, so it must move over before that is replaced.
    ctx.manifest["sequence_progression_mode"] = adventure.sequence_progression_mode
    adventure.original_manifest = ctx.manifest  # type: ignore[assignment]
    dyn_gen = adventure_field(ctx.manifest, "dynamic_generation")
    if isinstance(dyn_gen, dict):
        adventure.dynamic_generation = dyn_gen  # type: ignore[assignment]
