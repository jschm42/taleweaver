"""Structural adventure-template validator.

Pure-function linter that walks the editor payload (AdventureTemplateDebugResponse)
and emits ValidationFinding objects. No LLM, no I/O — fully deterministic and fast.

The checks are intentionally conservative: only emit findings the engine can prove
from the data structure. Speculative or narrative judgments belong in the AI pass.
The individual checks live in :mod:`backend.core.world_validation`.
"""

from collections.abc import Callable
from typing import Any

from backend.core.script_validator import check_scripts_and_guards
from backend.core.world_validation import (
    chapters,
    combat_groups,
    companions,
    content_rating,
    conversations,
    cutscenes,
    dice_checks,
    entities,
    exit_access,
    features,
    gm_context,
    heroes,
    hidden_npcs,
    item_stacks,
    npc_memory,
    npc_routines,
    pool_npcs,
    progression,
    recipes,
    resting,
    scene_images,
    sections,
    spawners,
    status_effects,
    story,
    topology,
    travel,
)
from backend.core.world_validation.context import ValidationContext
from backend.schemas.validation import ValidationFinding

Check = Callable[[ValidationContext], list[ValidationFinding]]

CHECKS: tuple[Check, ...] = (
    story.check_empty_adventure,
    topology.check_unreachable_scenes,
    topology.check_exit_targets_exist,
    topology.check_exit_labels,
    topology.check_exit_locks,
    topology.check_duplicate_ids,
    topology.check_entity_placement,
    topology.check_npc_allowed_scenes,
    sections.check_scene_sections,
    sections.check_section_coverage,
    travel.check_script_unlocked_points,
    travel.check_region_travel,
    chapters.check_dynamic_chapter_starts,
    progression.check_key_progression,
    entities.check_item_references,
    entities.check_container_inventory,
    recipes.check_constructable_recipes,
    entities.check_switch_state_consistency,
    entities.check_switch_state_ids,
    entities.check_npc_stats,
    entities.check_npc_references,
    entities.check_npc_combat_profile,
    combat_groups.check_lonely_combat_groups,
    companions.check_starting_companions,
    companions.check_recruit_items,
    entities.check_reveal_targets,
    hidden_npcs.check_hidden_npc_reveal,
    npc_memory.check_hostile_npc_memory,
    npc_routines.check_routine_scenes,
    npc_routines.check_routine_clock,
    npc_routines.check_routine_days,
    pool_npcs.check_unused_pool_npcs,
    pool_npcs.check_expected_pool_npcs,
    item_stacks.check_stack_places,
    item_stacks.check_stack_items,
    item_stacks.check_resource_stacks,
    spawners.check_spawner_npcs,
    spawners.check_spawner_rules,
    spawners.check_spawner_clock,
    exit_access.check_access_npcs,
    exit_access.check_access_clock,
    resting.check_time_skip_clock,
    resting.check_time_skip_options,
    resting.check_rest_status_effects,
    scene_images.check_variants_clock,
    conversations.check_conversation_refs,
    conversations.check_topic_ids,
    cutscenes.check_cutscene_refs,
    dice_checks.check_dice_need_rpg,
    dice_checks.check_failure_costs,
    dice_checks.check_main_path_without_dice,
    entities.check_protagonist_items,
    heroes.check_has_characters,
    heroes.check_character_items,
    heroes.check_kit_extra_items,
    heroes.check_literal_hero_names,
    story.check_image_coverage,
    story.check_combat_needs_rpg_mode,
    story.check_story_fields,
    content_rating.check_content_rating,
    features.check_feature_switches,
    gm_context.check_premise,
    gm_context.check_chapter_refs,
    story.check_decorative_objects_overflow,
    story.check_hard_rule_references,
    status_effects.check_status_effect_definitions,
    status_effects.check_consumable_status_references,
    status_effects.check_uncureable_status_effects,
)

_SEVERITY_ORDER = {"error": 0, "warn": 1}


def validate_adventure(payload: Any) -> list[ValidationFinding]:
    """Run the structural validator over a debug payload.

    Accepts either an AdventureTemplateDebugResponse instance or a plain dict
    with the same shape (``adventure``, ``protagonist``, ``scenes``, ``npcs``,
    ``objects``, ``exits``, ``entities_all``).
    """
    ctx = ValidationContext.from_payload(payload)

    findings: list[ValidationFinding] = []
    for check in CHECKS:
        findings.extend(check(ctx))
    findings.extend(
        check_scripts_and_guards(ctx.raw, ctx.adventure, ctx.scenes, ctx.entities, ctx.exits)
    )

    # Sort: errors first, then by code (stable order for UI).
    findings.sort(key=lambda f: (_SEVERITY_ORDER.get(f.severity, 99), f.code, f.location or ""))
    return findings


__all__ = ["CHECKS", "ValidationFinding", "check_scripts_and_guards", "validate_adventure"]
