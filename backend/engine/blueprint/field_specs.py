"""Key tables that map blueprint ``key: value`` lines onto manifest schema fields.

Each tag kind owns a table of accepted keys. A key resolves to a ``FieldSpec``
whose ``target`` is the manifest field name. Dotted targets (``attack_trigger.guard_expression``)
address nested dicts, and the target ``*`` spreads a converter's dict result over
several fields.
"""

from __future__ import annotations

import re

from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.core.content_rules import normalize_content_guidelines
from backend.core.style_catalog import build_blueprint_image_styles, build_blueprint_tone
from backend.engine.attitudes.core import LABELS
from backend.engine.blueprint.access_converters import opening_days, opening_hours
from backend.engine.blueprint.check_converters import authored_check
from backend.engine.blueprint.conversation_converters import (
    conversation_topic,
    npc_relation,
)
from backend.engine.blueprint.converters import (
    STAT_ALIASES,
    ability_area,
    ability_cost,
    ability_damage,
    action_guard,
    boolean,
    chapter_ref,
    choice,
    dynamic_entity_depth,
    dynamic_entity_types,
    dynamic_instructions_scope,
    dynamic_max_depth,
    dynamic_max_npcs,
    dynamic_zone_id,
    ident,
    ident_list,
    integer,
    item_resource,
    item_stack,
    main_attack,
    movement,
    one_way,
    percent,
    stat_bonus,
    switch_outcome,
    switch_states,
    switch_transition,
    text,
    text_list,
    time_amount,
    weapon_cost,
    weapon_effects,
)
from backend.engine.blueprint.field_spec_base import FieldSpec
from backend.engine.blueprint.hero_converters import hero_tags
from backend.engine.blueprint.hero_field_specs import (
    HERO_KEYS,
    HERO_PROFILE_KEYS,
    HERO_WORLD_KEYS,
    KIT_KEYS,
)
from backend.engine.blueprint.rest_converters import ITEM_REST_KEYS, WORLD_REST_KEYS
from backend.engine.blueprint.routine_converters import routine_window
from backend.engine.blueprint.section_converters import (
    section_links,
    section_position,
    travel_duration,
)
from backend.engine.blueprint.spawner_converters import scene_spawner

# Stats a d20 roll can use (attack rolls, saves); "ac" is not one of them.
_ROLL_STATS = ("strength", "dexterity", "intelligence", "wisdom", "charisma")
_ROLL_STAT_ALIASES = {k: v for k, v in STAT_ALIASES.items() if v in _ROLL_STATS}


# Dice checks placed on a character, item, scene or exit (rule mode rpg), one per line.
_CHECK = FieldSpec("checks", authored_check, repeat=True)


def _script(target: str) -> FieldSpec:
    return FieldSpec(target, text, "script")


def _expr(target: str) -> FieldSpec:
    return FieldSpec(target, text, "expr")


def _ref(target: str) -> FieldSpec:
    return FieldSpec(target, ident, "ref")


def _refs(target: str) -> FieldSpec:
    return FieldSpec(target, ident_list, "refs")


def _hook(table: dict[str, FieldSpec], key: str, target: str) -> None:
    """Register ``key`` (script) and ``key_text`` (text) for an ``on_*_script/_text`` pair."""
    table[key] = _script(f"{target}_script")
    table[f"{key}_text"] = FieldSpec(f"{target}_text")


_DYNAMIC_MODEL_CONVERT = choice(
    "mechanics",
    "narration",
    "world_builder",
    aliases={
        "small": "mechanics",
        "pass1": "mechanics",
        "complex": "narration",
        "narrative": "narration",
        "story": "narration",
        "pass2": "narration",
        "worldbuilder": "world_builder",
        "generator": "world_builder",
        "world": "world_builder",
        "pass3": "world_builder",
    },
)

WORLD_KEYS: dict[str, FieldSpec] = {
    "language": FieldSpec("language"),
    "image_style": FieldSpec("selected_image_styles", build_blueprint_image_styles),
    "style": FieldSpec("selected_image_styles", build_blueprint_image_styles),
    "visual_style": FieldSpec("selected_image_styles", build_blueprint_image_styles),
    "tone": FieldSpec("selected_tone", build_blueprint_tone),
    "narrative_tone": FieldSpec("selected_tone", build_blueprint_tone),
    "plot": FieldSpec("plot"),
    # The Game Master's setting frame (no twists); the GM never sees the plot.
    "premise": FieldSpec("premise"),
    "setting": FieldSpec("premise"),
    "rules": FieldSpec("rules"),
    "age_rating": FieldSpec(
        "age_rating",
        lambda raw: normalize_age_rating(raw, strict=True),
    ),
    "content_warnings": FieldSpec(
        "content_warnings",
        lambda raw: normalize_content_warnings(raw, strict=True),
    ),
    "content_guidelines": FieldSpec("content_guidelines", normalize_content_guidelines),
    "content_rules": FieldSpec("content_guidelines", normalize_content_guidelines),
    "intro": FieldSpec("intro_text"),
    "teaser": FieldSpec("teaser"),
    "cover": FieldSpec("cover_appearance"),
    # Title track: a [Audio: ID] track, played as the library tile preview.
    "title_audio": _ref("title_track_id"),
    "title_song": _ref("title_track_id"),
    "title_music": _ref("title_track_id"),
    # The adventure's intro and outcome cut-scenes: [Cutscene] entries shown at start, win, or game over.
    "intro_cutscene": _ref("intro_cutscene_id"),
    "cutscene": _ref("intro_cutscene_id"),
    "win_cutscene": _ref("win_cutscene_id"),
    "victory_cutscene": _ref("win_cutscene_id"),
    "completed_cutscene": _ref("win_cutscene_id"),
    "game_over_cutscene": _ref("game_over_cutscene_id"),
    "gameover_cutscene": _ref("game_over_cutscene_id"),
    "lose_cutscene": _ref("game_over_cutscene_id"),
    "defeat_cutscene": _ref("game_over_cutscene_id"),
    "win": FieldSpec("completed_condition"),
    "lose": FieldSpec("gameover_condition"),
    # At 0 HP: game_over (default) or respawn at the last revival point with a share of max HP.
    "at_zero_hp": FieldSpec(
        "game_over_rules.on_zero_hp",
        choice("game_over", "respawn", aliases={"gameover": "game_over", "revive": "respawn"}),
    ),
    "respawn_hp": FieldSpec("game_over_rules.respawn_hp_percent", percent),
    # NPC conversations: NPCs talk with each other on their own; gossip spreads memories.
    "npc_chatter": FieldSpec(
        "npc_conversations.chatter",
        choice("OFF", "RARE", "NORMAL", "LIVELY", aliases={"none": "OFF", "often": "LIVELY"}),
    ),
    "gossip": FieldSpec("npc_conversations.gossip", boolean),
    **WORLD_REST_KEYS,
    # Fast travel to unlocked fast travel points (default yes).
    "fast_travel": FieldSpec("fast_travel_enabled", boolean),
    "win_guard": _expr("completed_guard_expression"),
    "lose_guard": _expr("gameover_guard_expression"),
    "init_script": _script("init_script"),
    "progression": FieldSpec("sequence_progression_mode", choice("linear", "dynamic")),
    "sequence_progression": FieldSpec("sequence_progression_mode", choice("linear", "dynamic")),
    "dynamic_scene_images": FieldSpec(
        "dynamic_generation.scene_image_mode", choice("off", "inherit", "simple", "hq")
    ),
    "dynamic_scene_image_mode": FieldSpec(
        "dynamic_generation.scene_image_mode", choice("off", "inherit", "simple", "hq")
    ),
    "dynamic_npc_images": FieldSpec(
        "dynamic_generation.npc_image_mode", choice("off", "simple", "hq")
    ),
    "dynamic_npc_image_mode": FieldSpec(
        "dynamic_generation.npc_image_mode", choice("off", "simple", "hq")
    ),
    "dynamic_item_images": FieldSpec(
        "dynamic_generation.item_image_mode", choice("off", "simple", "hq")
    ),
    "dynamic_item_image_mode": FieldSpec(
        "dynamic_generation.item_image_mode", choice("off", "simple", "hq")
    ),
    "dynamic_object_images": FieldSpec(
        "dynamic_generation.item_image_mode", choice("off", "simple", "hq")
    ),
    "dynamic_audio": FieldSpec(
        "dynamic_generation.audio_mode",
        choice(
            "inherit",
            "empty",
            "generate",
            aliases={"off": "empty", "disabled": "empty", "none": "empty", "silent": "empty"},
        ),
    ),
    "dynamic_audio_mode": FieldSpec(
        "dynamic_generation.audio_mode",
        choice(
            "inherit",
            "empty",
            "generate",
            aliases={"off": "empty", "disabled": "empty", "none": "empty", "silent": "empty"},
        ),
    ),
    "dynamic_music": FieldSpec(
        "dynamic_generation.audio_mode",
        choice(
            "inherit",
            "empty",
            "generate",
            aliases={"off": "empty", "disabled": "empty", "none": "empty", "silent": "empty"},
        ),
    ),
    "dynamic_model": FieldSpec("dynamic_generation.generation_model", _DYNAMIC_MODEL_CONVERT),
    "dynamic_generation_model": FieldSpec(
        "dynamic_generation.generation_model", _DYNAMIC_MODEL_CONVERT
    ),
    "dynamic_max_npcs": FieldSpec("dynamic_generation.max_npcs", dynamic_max_npcs),
    "dynamic_quotes": FieldSpec("dynamic_generation.interlude_quote_enabled", boolean),
    "dynamic_interlude": FieldSpec("dynamic_generation.interlude_quote_enabled", boolean),
}

PROTAGONIST_KEYS: dict[str, FieldSpec] = {
    **HERO_PROFILE_KEYS,
    "inventory": _refs("starting_inventory"),
    "weapon": _ref("starting_equipment.MainHand"),
    "offhand": _ref("starting_equipment.OffHand"),
    "armor": _ref("starting_equipment.Chest"),
}
_hook(PROTAGONIST_KEYS, "on_hp_change", "on_hp_change")
_hook(PROTAGONIST_KEYS, "on_status_change", "on_status_change")

_DYNAMIC_DANGER_CONVERT = choice("peaceful", "low", "medium", "high", "deadly", "random")
_DYNAMIC_AUDIO_CONVERT = choice(
    "inherit",
    "empty",
    "generate",
    aliases={"off": "empty", "disabled": "empty", "none": "empty", "silent": "empty"},
)
_DYNAMIC_COMMON_KEYS: dict[str, FieldSpec] = {
    "dynamic_zone": FieldSpec("dynamic_zone.zone_id", dynamic_zone_id),
    "zone": FieldSpec("dynamic_zone.zone_id", dynamic_zone_id),
    "zone_id": FieldSpec("dynamic_zone.zone_id", dynamic_zone_id),
    "theme": FieldSpec("dynamic_zone.theme"),
    "zone_theme": FieldSpec("dynamic_zone.theme"),
    "danger": FieldSpec("dynamic_zone.danger_level", _DYNAMIC_DANGER_CONVERT),
    "danger_level": FieldSpec("dynamic_zone.danger_level", _DYNAMIC_DANGER_CONVERT),
    "max_npcs": FieldSpec("dynamic_zone.max_npcs", dynamic_max_npcs),
    "audio_mode": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "music_mode": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "dynamic_audio": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "dynamic_music": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "generation_model": FieldSpec("dynamic_zone.generation_model", _DYNAMIC_MODEL_CONVERT),
    "dynamic_model": FieldSpec("dynamic_zone.generation_model", _DYNAMIC_MODEL_CONVERT),
    "allowed_types": FieldSpec("dynamic_zone.allowed_entity_types", dynamic_entity_types),
    "allowed_entities": FieldSpec("dynamic_zone.allowed_entity_types", dynamic_entity_types),
    "allowed_entity_types": FieldSpec("dynamic_zone.allowed_entity_types", dynamic_entity_types),
    "instructions": FieldSpec("dynamic_zone.instructions"),
    "prompt": FieldSpec("dynamic_zone.instructions"),
    "zone_instructions": FieldSpec("dynamic_zone.instructions"),
    "instructions_scope": FieldSpec("dynamic_zone.instructions_scope", dynamic_instructions_scope),
    "scope": FieldSpec("dynamic_zone.instructions_scope", dynamic_instructions_scope),
    "cluster_consistency": FieldSpec("dynamic_zone.cluster_consistency", boolean),
    "consistent_cluster": FieldSpec("dynamic_zone.cluster_consistency", boolean),
    "consistency": FieldSpec("dynamic_zone.cluster_consistency", boolean),
    "on_after_generated": _script("dynamic_zone.on_after_generated_script"),
    "on_after_generated_script": _script("dynamic_zone.on_after_generated_script"),
}

SCENE_KEYS: dict[str, FieldSpec] = {
    "decor": FieldSpec("decorative_objects", text_list),
    "check": _CHECK,
    # Copies of a pool NPC that fill the scene on their own, one spawner per line.
    "spawn": FieldSpec("spawners", scene_spawner, repeat=True),
    # Track of the audio library ([Audio: ID]) that plays in this scene.
    "audio": _ref("audio_track_id"),
    "music": _ref("audio_track_id"),
    # Revival point: in respawn mode a fallen protagonist wakes up at the last one reached.
    "respawn": FieldSpec("is_respawn_point", boolean),
    "revival_point": FieldSpec("is_respawn_point", boolean),
    # World section ([Section: ID]) the scene belongs to.
    "section": _ref("section_id"),
    "region": _ref("section_id"),
    # Fast travel point; unlocked on the first visit, or only by a script.
    "fast_travel": FieldSpec("is_fast_travel_point", boolean),
    "waypoint": FieldSpec("is_fast_travel_point", boolean),
    "fast_travel_unlock": FieldSpec("fast_travel_unlock", choice("visit", "script")),
    # Scene helper block: functions/constants every script can call (like init_script).
    "helpers": _script("helpers_script"),
    "dynamic": FieldSpec("dynamic_zone.enabled", boolean),
    **_DYNAMIC_COMMON_KEYS,
}
_hook(SCENE_KEYS, "on_enter", "on_enter_scene")
_hook(SCENE_KEYS, "on_leave", "on_leave_scene")

EXIT_KEYS: dict[str, FieldSpec] = {
    "via": FieldSpec("label"),
    "check": _CHECK,
    "label": FieldSpec("label"),
    "locked": FieldSpec("is_locked", boolean),
    # The target scene is known from the start (name and image on the exit tile and map).
    "revealed": FieldSpec("is_revealed", boolean),
    "lock": FieldSpec("lock_description"),
    "code": FieldSpec("code_to_unlock"),
    "key_item": _ref("item_to_unlock"),
    "rule": FieldSpec("rule_to_unlock"),
    "guard": _expr("unlock_expression"),
    "bidirectional": FieldSpec("is_bidirectional", boolean),
    "one_way": FieldSpec("is_bidirectional", one_way),
    **_DYNAMIC_COMMON_KEYS,
    "max_depth": FieldSpec("dynamic_zone.max_depth", dynamic_max_depth),
    "depth": FieldSpec("dynamic_zone.max_depth", dynamic_max_depth),
    "audio": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "music": FieldSpec("dynamic_zone.audio_mode", _DYNAMIC_AUDIO_CONVERT),
    "cul_de_sac": FieldSpec("dynamic_zone.cul_de_sac_on_max_depth", boolean),
    "cul_de_sac_on_max_depth": FieldSpec("dynamic_zone.cul_de_sac_on_max_depth", boolean),
    "return_direction": FieldSpec("dynamic_zone.return_exit_direction"),
    "return_exit_direction": FieldSpec("dynamic_zone.return_exit_direction"),
    # Solo passage: the protagonist's companion stays behind.
    "companions": FieldSpec("companions_allowed", boolean),
    "solo": FieldSpec("companions_allowed", one_way),
    # Travel time of a long way ("8h", "2d") and how the journey is described.
    "travel": FieldSpec("travel_minutes", travel_duration),
    "travel_time": FieldSpec("travel_minutes", travel_duration),
    "travel_label": FieldSpec("travel_label"),
    # Opening hours of the way FROM -> TO (leaving is always free).
    "open_hours": FieldSpec("access.open_hours", opening_hours),
    "open_days": FieldSpec("access.days", opening_days),
    "open_with": _ref("access.requires_npc_present"),
    "closed_text": FieldSpec("access.closed_text"),
}
_hook(EXIT_KEYS, "on_unlock", "on_unlock_success")
_hook(EXIT_KEYS, "on_unlock_fail", "on_unlock_failure")
_hook(EXIT_KEYS, "on_open", "on_open_exit")
_hook(EXIT_KEYS, "on_use", "on_exit_used")

NPC_KEYS: dict[str, FieldSpec] = {
    "in": _ref("start_scene_id"),
    # Room depth inside a dynamic zone (``in: ZONE_ID``), see blueprint/zone_entities.py.
    "depth": FieldSpec("dynamic_depth", dynamic_entity_depth),
    "position": FieldSpec("spatial_position"),
    "type": FieldSpec("npc_type", choice("HUMANOID", "ANIMAL", "MONSTER", "BEING")),
    "goal": FieldSpec("goal"),
    "character": FieldSpec("character"),
    "appearance": FieldSpec("appearance"),
    "notes": FieldSpec("notes"),
    "hp": FieldSpec("hp", integer),
    "mana": FieldSpec("mana", integer),
    "stamina": FieldSpec("stamina", integer),
    "moves": FieldSpec("*", movement),
    "allowed_scenes": _refs("allowed_scenes"),
    "attackable": FieldSpec("is_attackable", boolean),
    "killable": FieldSpec("is_killable", boolean),
    "hidden": FieldSpec("is_hidden", boolean),
    "reveal_guard": _expr("reveal_guard_expression"),
    "inventory": _refs("inventory"),
    "main_attack": FieldSpec("main_attack", main_attack),
    # Deprecated: NPC equipment items (fallback only). Use main_attack and ac instead.
    "weapon": _ref("equipped_weapon_id"),
    "armor": _ref("equipped_armor_id"),
    "attack": FieldSpec(
        "attack_mode",
        choice("PASSIVE", "ATTACK_ON_SIGHT", aliases={"on_sight": "ATTACK_ON_SIGHT"}),
    ),
    "attack_when_holding": _ref("attack_trigger.required_item_id"),
    "attack_after_scene": _ref("attack_trigger.required_scene_id"),
    "attack_after_defeat": _ref("attack_trigger.required_defeated_npc_id"),
    "attack_guard": _expr("attack_trigger.guard_expression"),
    "group": FieldSpec("combat_group", ident),
    "assist": FieldSpec(
        "assist_mode",
        choice(
            "GROUP",
            "ANYONE",
            "NEVER",
            aliases={"any": "ANYONE", "all": "ANYONE", "none": "NEVER", "bystander": "NEVER"},
        ),
    ),
    "special_chance": FieldSpec("special_chance", integer),
    # NPC memory: lasting facts about the protagonist (0 = off).
    "memory": FieldSpec("memory_slots", integer),
    # How the NPC feels about the protagonist at the start (rpg rules).
    "attitude": FieldSpec(
        "attitude",
        choice(
            *LABELS.values(),
            aliases={str(value): label for value, label in LABELS.items()} | {"+1": "friendly"},
        ),
    ),
    # What the player may talk it into, and what it never does.
    "check": _CHECK,
    "red_line": FieldSpec("red_lines", text, repeat=True),
    # NPC conversations: how this NPC sees others, opt-out of chatter, overheard topics.
    "relation": FieldSpec("relations", npc_relation, repeat=True),
    "chatty": FieldSpec("chatty", boolean),
    "topic": FieldSpec("conversation_topics", conversation_topic, repeat=True),
    # Daily routine: one time window per line, the first matching one wins.
    "routine": FieldSpec("routine", routine_window, repeat=True),
    "stay_while_engaged": FieldSpec("stay_while_engaged", boolean),
    # Pool NPC: only copies of it appear (tw.npcs.spawn).
    "pool": FieldSpec("is_template", boolean),
    # Companion (sidekick): any of these keys makes the NPC a companion.
    "companion": FieldSpec("companion.recruitable", boolean),
    "in_party": FieldSpec("companion.starts_in_party", boolean),
    "tactics": FieldSpec(
        "companion.tactics", choice("BALANCED", "OFFENSIVE", "DEFENSIVE", "SUPPORT")
    ),
    "banter": FieldSpec("companion.banter", choice("NORMAL", "QUIET", "CHATTY")),
    "downed_recovery": FieldSpec("companion.downed_recovery"),
    "recruit": FieldSpec("companion.recruit_mode", choice("SCRIPT", "INSTANT", "ITEM")),
    "recruit_item": FieldSpec("companion.recruit_item_id", ident),
    "recruit_hint": FieldSpec("companion.recruit_hint"),
}
for _alias, _stat in STAT_ALIASES.items():
    NPC_KEYS[_alias] = FieldSpec(_stat, integer)
_hook(NPC_KEYS, "on_defeat", "on_defeat")
_hook(NPC_KEYS, "on_meet", "on_protagonist_enters_scene")
_hook(NPC_KEYS, "on_interact", "on_interact")
_hook(NPC_KEYS, "on_receive_item", "on_receive_item")
_hook(NPC_KEYS, "on_recruit", "on_recruit_success")
_hook(NPC_KEYS, "on_recruit_fail", "on_recruit_failure")

ITEM_TYPES = (
    "CONSUMABLE",
    "WEARABLE",
    "STATIC",
    "CONSTRUCTABLE",
    "PICKABLE",
    "WEAPON",
    "TOOL",
    "KEY",
    "READABLE",
    "CONTAINER",
    "SWITCH",
    "CONTAINER_SWITCH",
    "TIME_SKIP",
)
ITEM_KEYS: dict[str, FieldSpec] = {
    "in": _ref("start_scene_id"),
    "depth": FieldSpec("dynamic_depth", dynamic_entity_depth),
    "position": FieldSpec("spatial_position"),
    "type": FieldSpec("item_type", choice(*ITEM_TYPES)),
    "appearance": FieldSpec("appearance"),
    "slots": FieldSpec("wearable_slots", text_list),
    "hidden": FieldSpec("is_hidden", boolean),
    "reveal": FieldSpec("reveal_rule"),
    "portable": FieldSpec("is_portable", boolean),
    "locked": FieldSpec("locked", boolean),
    "check": _CHECK,
    "quest": FieldSpec("quest_item", boolean),
    "quest_item": FieldSpec("quest_item", boolean),
    "code": FieldSpec("code_to_unlock"),
    "unlock_item": _ref("item_to_unlock"),
    "unlock_rule": FieldSpec("rule_to_unlock"),
    "unlock_guard": _expr("unlock_expression"),
    "contains": _refs("inventory"),
    "min_items": FieldSpec("min_items", integer),
    "max_items": FieldSpec("max_items", integer),
    "combine": _refs("combination_ingredients"),
    "results": _refs("result_item_ids"),
    "result": _refs("result_item_ids"),
    "keep": _refs("kept_ingredients"),
    "craft_guard": _expr("craft_guard_expression"),
    "reveals": _ref("reveals_item_id"),
    "bonus": FieldSpec("*", stat_bonus),
    "heal": FieldSpec("hp_change", integer),
    "stamina": FieldSpec("stamina_change", integer),
    "mana": FieldSpec("mana_change", integer),
    "damage": FieldSpec("damage_dice"),
    "cost": FieldSpec("*", weapon_cost),
    "category": FieldSpec("weapon_category", choice("MELEE", "RANGED", "MAGIC")),
    "hit": FieldSpec("weapon_hit_stat", choice(*_ROLL_STATS, aliases=_ROLL_STAT_ALIASES)),
    "hit_effects": FieldSpec("weapon_effects", weapon_effects),
    "text": FieldSpec("text_log_content"),
    "format": FieldSpec("text_log_format", choice("DOCUMENT", "SCROLL", "BOOK", "SIGN")),
    "states": FieldSpec("*", switch_states),
    "initial": FieldSpec("switch_initial_state", lambda raw: raw.strip().upper()),
    "disabled_states": _refs("switch_disabled_states"),
    "status_text": FieldSpec("switch_status_text"),
    "transition": FieldSpec("switch_transitions", switch_transition, "transition", repeat=True),
    "outcome": FieldSpec("switch_outcomes", switch_outcome, "outcome", repeat=True),
    "action_guard": FieldSpec("action_guards", action_guard, "action_guard", repeat=True),
    "tags": FieldSpec("tags", hero_tags),
    "resource": FieldSpec("resource", item_resource),
    "stack": FieldSpec("stack", item_stack),
    **ITEM_REST_KEYS,
}
for _key, _target in (
    ("on_pickup", "on_pickup"),
    ("on_drop", "on_drop"),
    ("on_equip", "on_equip"),
    ("on_unequip", "on_unequip"),
    ("on_interact", "on_interact"),
    ("on_use", "on_interact"),
    ("on_unlock", "on_unlock_success"),
    ("on_unlock_fail", "on_unlock_failure"),
    ("on_items_added", "on_items_added"),
    ("on_items_removed", "on_items_removed"),
    ("on_read", "on_read"),
    ("on_craft", "on_craft_success"),
    ("on_craft_fail", "on_craft_failure"),
    ("on_depleted", "on_depleted"),
    ("on_stack_added", "on_stack_added"),
    ("on_stack_removed", "on_stack_removed"),
    ("on_stack_empty", "on_stack_empty"),
):
    _hook(ITEM_KEYS, _key, _target)
for _switch_key, _switch_target in (
    ("on_success", "on_success_script"),
    ("on_success_script", "on_success_script"),
    ("on_switch", "on_success_script"),
    ("on_fail", "on_failure_script"),
    ("on_failure", "on_failure_script"),
    ("on_failure_script", "on_failure_script"),
    ("on_switch_fail", "on_failure_script"),
):
    ITEM_KEYS[_switch_key] = _script(_switch_target)

_GOAL_KEYS: dict[str, FieldSpec] = {
    "goal_item": _ref("required_item_id"),
    "goal_scene": _ref("required_scene_id"),
    "defeat": _ref("required_defeated_npc_id"),
    "guard": _expr("guard_expression"),
    "xp": FieldSpec("exp_reward", integer),
}

SEQUENCE_KEYS: dict[str, FieldSpec] = {
    **_GOAL_KEYS,
    "description": FieldSpec("description"),
    "end": FieldSpec("end_condition"),
    "walkthrough": FieldSpec("walkthrough"),
    # Secret GM notes for this chapter only (what is true now, the twist it may reveal).
    "gm_brief": FieldSpec("gm_brief"),
    # Entering this scene starts the sequence (mainly for dynamic progression).
    "activation": _ref("activation_scene_id"),
    # ... if this expression is true at that moment.
    "activation_guard": _expr("activation_guard_expression"),
    # Solo chapter: the companion does not follow into new scenes.
    "companions": FieldSpec("companions_allowed", boolean),
    "solo": FieldSpec("companions_allowed", one_way),
    # Deadly chapter: 0 HP ends the adventure even in respawn mode.
    "respawn": FieldSpec("respawn_allowed", boolean),
    # NPC daily routines stand still while this chapter is active.
    "routines_paused": FieldSpec("routines_paused", boolean),
    # No fast travel while this chapter is active.
    "fast_travel": FieldSpec("fast_travel_allowed", boolean),
}
for _alias in ("brief", "gm", "secret", "secrets", "gm_notes"):
    SEQUENCE_KEYS[_alias] = SEQUENCE_KEYS["gm_brief"]
for _alias in ("lore", "intro", "chapter_description"):
    SEQUENCE_KEYS[_alias] = SEQUENCE_KEYS["description"]
for _alias in ("activation_scene", "activation_scene_id", "start_in"):
    SEQUENCE_KEYS[_alias] = SEQUENCE_KEYS["activation"]
for _alias in ("activation_guard_expression", "start_guard"):
    SEQUENCE_KEYS[_alias] = SEQUENCE_KEYS["activation_guard"]
# Legacy line prefixes understood by the original sequence parser.
for _alias in ("required_item", "required_item_id", "key_item", "item", "item_id"):
    SEQUENCE_KEYS[_alias] = _GOAL_KEYS["goal_item"]
for _alias in ("required_scene", "required_scene_id", "target_scene", "scene", "scene_id"):
    SEQUENCE_KEYS[_alias] = _GOAL_KEYS["goal_scene"]
for _alias in (
    "required_defeated_npc",
    "required_defeated_npc_id",
    "defeated_npc",
    "defeated_npc_id",
    "defeat_npc",
    "defeat_npc_id",
    "npc_to_defeat",
):
    SEQUENCE_KEYS[_alias] = _GOAL_KEYS["defeat"]
for _alias in ("end_condition", "completion_condition", "condition"):
    SEQUENCE_KEYS[_alias] = SEQUENCE_KEYS["end"]
_hook(SEQUENCE_KEYS, "on_start", "on_start_sequence")
_hook(SEQUENCE_KEYS, "on_end", "on_end_sequence")
# Sequence helper block: functions/constants every script can call (like init_script).
SEQUENCE_KEYS["helpers"] = _script("helpers_script")
# Cut-scene shown when the chapter starts ([Cutscene] block, blueprint/cutscene_blocks.py).
SEQUENCE_KEYS["cutscene"] = SEQUENCE_KEYS["start_cutscene"] = _ref("start_cutscene_id")
# [Cutscene]: prose lines are the slides; `image N:` is slide N's image prompt.
CUTSCENE_KEYS: dict[str, FieldSpec] = {
    "style": FieldSpec("image_style"),
    "image_style": FieldSpec("image_style"),
    "audio": FieldSpec("audio_track_id", ident),
    **{f"image_{n}": FieldSpec(f"image_{n}") for n in range(1, 13)},
}

RULE_KEYS: dict[str, FieldSpec] = {
    "when": FieldSpec("condition"),
    "guard": _expr("guard_expression"),
    "max": FieldSpec("max_triggers", integer),
    "script": _script("script"),
    "text": FieldSpec("text"),
}

SCRIPT_TRIGGERS = (
    "on_init",
    "on_enter_scene",
    "on_interact",
    "on_turn_start",
    "on_turn_end",
    "on_logic_pass_done",
    "on_narration_done",
    "on_time_reached",
    "on_respawn",
    "on_rest",
    "on_conversation_heard",
    "on_enter_section",
    "on_leave_section",
)
SCRIPT_KEYS: dict[str, FieldSpec] = {
    "trigger": FieldSpec("trigger", choice(*SCRIPT_TRIGGERS)),
    "target": _ref("target_id"),
    # on_time_reached: elapsed in-game time ("90", "2h 30m", "1d"), stored as minutes.
    "at": FieldSpec("target_id", time_amount),
    "code": _script("code"),
}

SIDEQUEST_KEYS: dict[str, FieldSpec] = {
    **_GOAL_KEYS,
    "goal": FieldSpec("goal"),
    "impact": FieldSpec("impact"),
    # The region where the quest continues (a hint for the player and the Play-Agent).
    "section": _ref("section_id"),
    "region": _ref("section_id"),
    # The chapter the quest belongs to: the GM sees it from that chapter on.
    "chapter": FieldSpec("sequence_id", chapter_ref),
    "sequence": FieldSpec("sequence_id", chapter_ref),
}

AWARD_KEYS: dict[str, FieldSpec] = {
    **{key: spec for key, spec in _GOAL_KEYS.items() if key != "xp"},
    "chapter": FieldSpec("sequence_id", chapter_ref),
    "sequence": FieldSpec("sequence_id", chapter_ref),
    "tier": FieldSpec("tier", choice("bronze", "silver", "gold", "negative")),
    "requires": FieldSpec("requirement"),
}

# [Audio: ID] Name - a track of the audio library; the body text is a hint for its prompt.
AUDIO_KEYS: dict[str, FieldSpec] = {
    "prompt": FieldSpec("prompt"),
}

ABILITY_KEYS: dict[str, FieldSpec] = {
    "kind": FieldSpec("action_type", choice("ATTACK", "HEAL", "UTILITY")),
    "category": FieldSpec("category", choice("MAGIC", "MELEE", "RANGED", "SOCIAL", "OTHER")),
    "cost": FieldSpec("*", ability_cost),
    "stat": FieldSpec(
        "success_stat", choice("strength", "dexterity", "intelligence", "wisdom", "charisma")
    ),
    "dc": FieldSpec("difficulty", integer),
    "damage": FieldSpec("*", ability_damage),
    "heals": FieldSpec("heal_target", choice("self", "ally")),
    "area": FieldSpec("*", ability_area),
    "save": FieldSpec("save_stat", choice(*_ROLL_STATS, aliases=_ROLL_STAT_ALIASES)),
    "spare_passive": FieldSpec("spares_passive", boolean),
    "outcome": FieldSpec("outcome_description"),
    "locked": FieldSpec("is_locked", boolean),
    "unlock_item": _ref("unlock_required_item_id"),
    "unlock_scene": _ref("unlock_required_scene_id"),
    "unlock_defeat": _ref("unlock_required_defeated_npc_id"),
    "unlock_guard": _expr("unlock_guard_expression"),
    "unlock_text": FieldSpec("unlock_text"),
}
_hook(ABILITY_KEYS, "on_success", "on_success")
_hook(ABILITY_KEYS, "on_fail", "on_failure")

TALENT_KEYS: dict[str, FieldSpec] = {
    "target": FieldSpec(
        "target_type",
        choice("NONE", "NPC", "ITEM", "ANY", aliases={"object": "ITEM", "character": "NPC"}),
    ),
    "cost": FieldSpec("*", ability_cost),
    "uses": FieldSpec("max_uses", integer),
    "gm": FieldSpec("gm_hint"),
    "gm_hint": FieldSpec("gm_hint"),
    **{key: spec for key, spec in ABILITY_KEYS.items() if key.startswith(("locked", "unlock"))},
}
_hook(TALENT_KEYS, "on_use", "on_use")

# [Section: ID] Label - a region of the world map; the body text is its description.
SECTION_KEYS: dict[str, FieldSpec] = {
    "description": FieldSpec("description"),
    "position": FieldSpec("*", section_position),
    "status": FieldSpec(
        "status",
        choice("built", "stub", aliases={"planned": "stub", "ready": "built", "done": "built"}),
    ),
    "brief": FieldSpec("brief"),
    "links": FieldSpec("planned_links", section_links),
}

# (tag kind, key) -> what to use instead; the parser warns but still applies the key.
DEPRECATED_KEYS: dict[tuple[str, str], str] = {
    ("npc", "weapon"): "use main_attack (no item needed)",
    ("npc", "armor"): "use ac",
}

KEY_TABLES: dict[str, dict[str, FieldSpec]] = {
    "world": WORLD_KEYS,
    "protagonist": PROTAGONIST_KEYS,
    "scene": SCENE_KEYS,
    "exit": EXIT_KEYS,
    "npc": NPC_KEYS,
    "item": ITEM_KEYS,
    "sequence": SEQUENCE_KEYS,
    "rule": RULE_KEYS,
    "script": SCRIPT_KEYS,
    "sidequest": SIDEQUEST_KEYS,
    "award": AWARD_KEYS,
    "audio": AUDIO_KEYS,
    "cutscene": CUTSCENE_KEYS,
    "section": SECTION_KEYS,
    "ability": ABILITY_KEYS,
    "talent": TALENT_KEYS,
    "hero": HERO_KEYS,
    "kit": KIT_KEYS,
}
WORLD_KEYS.update(HERO_WORLD_KEYS)


def normalize_key(raw: str) -> str:
    return re.sub(r"[\s\-]+", "_", raw.strip().lower())
