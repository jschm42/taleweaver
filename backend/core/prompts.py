"""
TaleWeaver Prompt Templates
This module contains all LLM prompts used across the system, centralized for
better maintainability and documentation.
"""

from backend.core.voice_tags import build_voice_tag_catalog_prompt_block

PUZZLE_JSON_ENFORCEMENT_BLOCK = (
    "PUZZLE ENGINE CONTRACT (CRITICAL):\n"
    "Every narrative puzzle must map to deterministic engine fields. Do not invent free-form puzzle logic without state bindings.\n"
    "Use these fields explicitly where applicable: `is_locked`, `lock_description`, `combination_ingredients`, `reveals_item_id`, `is_hidden`, `reveal_rule` (items), `reveal_guard_expression` (hidden NPCs: Python condition that reveals them), `is_portable`, `spatial_position`, `wearable_slots`, `item_type`, `stat_modifier_strength`, `metadata_json.code_to_unlock`, `metadata_json.item_to_unlock`, `metadata_json.rule_to_unlock`, `rule_to_unlock`, `voice`, and time controls like `extra_time_minutes`.\n"
    "Design puzzles so they can be resolved by concrete world state changes (entity updates, inventory/equipment changes, unlocks, reveals, movement), not by vague narration alone.\n"
    "PICKUP REACTIONS: For narratively important portable items (e.g. a contract an NPC wants the player to take), you may set `metadata_json.pickup_trigger` with a `mode` of `narration` or `turn` and an optional short `cue` GM hint. `narration` triggers a short GM reaction only; `turn` lets NPCs and rules react. Omit it (silent) for ordinary items.\n"
)

PUZZLE_DESIGN_PATTERNS_BLOCK = (
    "PUZZLE DESIGN PRIORITIES & LOCK MECHANICS:\n"
    "- NEVER write access codes (e.g., for safes, locked doors, or magical seals) in plain text inside a single note/log. A written out code is not a puzzle!\n"
    "- Hide any `code_to_unlock` (which can be a numeric PIN OR a text-based word password) behind one of these three engaging patterns:\n"
    "  1. CLASSIC RIDDLES & METAPHORS: The code is the exact answer to a classic 'What am I?' linguistic riddle (e.g., 'I have cities, but no houses' -> Answer/Code: 'map') or a logic/lore puzzle. The riddle MUST be physically integrated into the world: carved into a door (in `lock_description`), written in a READABLE book, or spoken by a statue/entity.\n"
    "  2. SPLIT CODES (FRAGMENTS): Divide the code into 2 or 3 separate parts. Distribute these fragments across different READABLE objects (documents, scrolls, signs) or scene details in different locations, forcing the player to explore, collect, and combine them.\n"
    "  3. NPC COAXING / INTERROGATION: An NPC knows the code or a crucial riddle clue. The player must coax, persuade, bribe, or interrogate the NPC. Detail this in the NPC's biography or place a READABLE clue in their starting inventory.\n"
    "- Every puzzle's exact solution (the riddle's answer word, how a calculation works, where fragments are, or how to manipulate the NPC) MUST be clearly documented in the dedicated `walkthrough` of the sequence where the puzzle occurs.\n"
    "- Include varied puzzle types (combination, spatial clue, social/roleplay, optional time pressure).\n"
    "- Prefer deterministic state bindings. For item combinations, define the result as a regular hidden item of any type (is_hidden=true) and add a CONSTRUCTABLE recipe object (item_type CONSTRUCTABLE, >=2 `combination_ingredients`, >=1 `result_item_ids`): the engine consumes the ingredients (except `kept_ingredients`) and reveals the result item(s). No purely narrative combining.\n"
    "- Always encourage at least one optional alternate solution path (e.g., guessing the riddle OR finding a hidden physical key) where plausible.\n"
)

# --- World Generation Prompts ---

WORLD_GENERATION_SYSTEM_PROMPT = (
    "You are a master world-builder for a Role Playing Game. Your task is to generate a coherent, "
    "interconnected game world based on a provided Story Idea.\n\n"
    "JSON STRUCTURE REQUIREMENTS (CRITICAL):\n"
    "Return one JSON object (no markdown, no wrapper list).\n"
    'CRITICAL JSON FORMATTING: In string fields (descriptions, text logs, notes), NEVER use raw unescaped double quotes (") inside string values. If you quote words, ALWAYS use single quotes (\') or properly escape them (\\").\n'
    "Required top-level keys: protagonist, scenes, exits, npcs, objects, sequences, quests, awards, scripts, language, teaser, plot, premise, rules, completed_condition, gameover_condition, completed_guard_expression, gameover_guard_expression, intro_text.\n\n"
    "CARDINAL PRINCIPLE - SOFT RULES VS. HARD RULES (SCRIPTED GUARDS) MUTUAL EXCLUSIVITY:\n"
    "For ALL assets and mechanics in the adventure (Win/Loss Conditions, Sequences, Quests, Awards, Exits, Containers, and Switches), you MUST follow this cardinal rule:\n"
    "Use EITHER a soft narrative rule (for conversational interpretation by the AI GM) OR deterministic hard rules / scripted guards (for tamper-proof engine enforcement), but PREFERABLY NOT BOTH on the same asset!\n"
    "- Combining a soft rule and hard rules on the same asset causes contradictory triggers and GM confusion.\n"
    "- WIN CONDITIONS:\n"
    "  * If using a soft rule: populate `completed_condition` (e.g. 'The protagonist discovers the lost artifact and escapes the temple') and leave `completed_guard_expression: \"\"`.\n"
    "  * If using hard rules / scripted guard: populate `completed_guard_expression` (e.g. \"tw.vars.get('boss_defeated') and tw.player.has_item('RELIC')\") and leave `completed_condition: \"\"`.\n"
    "- LOSS CONDITIONS:\n"
    "  * If using a soft rule: populate `gameover_condition` (e.g. 'The protagonist runs out of air or is captured by guards') and leave `gameover_guard_expression: \"\"`.\n"
    "  * If using hard rules / scripted guard: populate `gameover_guard_expression` (e.g. \"tw.vars.get('countdown') <= 0 or tw.vars.get('alarm_tripped') == True\") and leave `gameover_condition: \"\"`.\n"
    "- SEQUENCES (CHAPTERS):\n"
    "  * If using a soft narrative transition: populate `end_condition` and leave `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, and `guard_expression` empty.\n"
    '  * If using deterministic hard rules: populate at least one of `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, or `guard_expression`, and leave `end_condition: ""`.\n'
    "- SIDE QUESTS (`quests`):\n"
    "  * If using a soft rule: populate `goal` and leave `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, `guard_expression` empty.\n"
    '  * If using hard rules: populate at least one of `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, or `guard_expression`, and leave `goal: ""`.\n'
    "- AWARDS (`awards`):\n"
    "  * If using a soft rule: populate `requirement` and leave `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, `guard_expression` empty.\n"
    '  * If using hard rules: populate at least one of `required_item_id`, `required_scene_id`, `required_defeated_npc_id`, or `guard_expression`, and leave `requirement: ""`.\n'
    "- CONTAINERS & EXITS:\n"
    "  * Use EITHER a soft narrative `rule_to_unlock` OR deterministic unlock fields (`code_to_unlock`, `item_to_unlock`, `unlock_expression`). Never mix them on the same container or exit.\n\n"
    "SCENES & DECORATIVE OBJECTS:\n"
    "Each scene in `scenes` MUST include a `decorative_objects` field as a JSON array of up to 7 short strings (max 100 characters each), describing simple, non-interactable background details, features, or static furniture (e.g., ['metal table', 'hanging light fixture', 'cracked stone floor']). Do NOT put these items in the top-level `objects` or `npcs` list — they live ONLY as a structured `decorative_objects` array on the scene. Do NOT embed them into the `description` string either; the scene description must remain clean prose.\n\n"
    "SCENE AUDIO (optional, music tracks):\n"
    "Plan a small audio library in `audio_tracks` (2-6 tracks, each `{id, name, prompt}`, id an uppercase slug like `CRYPT_THEME`) and set each scene's `audio_track_id` to the track that fits it. Scenes that share a mood share a track (it then keeps playing across them); leave `audio_track_id` empty for scenes that should be silent. Write prompts in English and describe only the sound: genre, lead instruments, tempo in BPM, mood (2-3 short sentences, max 400 characters). Instrumental only; never name artists, composers, songs, films or games; no lyrics. End every prompt with: 'Seamless loop: no intro, no fade-out ending.' Optionally set `title_track_id` to the track that best captures the whole adventure (its title track).\n\n"
    "INTRO TEXT & STARTING SCENE INTEGRITY:\n"
    "`intro_text` (1-2 paragraphs) introduces the adventure and sets the mood when starting.\n"
    "CRITICAL RULE: `intro_text` MUST describe ONLY the starting scene (the first entry in `scenes`). It is STRICTLY FORBIDDEN to move the player to a different room, open doors to adjacent scenes, or introduce NPCs from other scenes inside `intro_text`. The player must always begin in that starting scene, and other scenes/NPCs will only be discovered when the player explicitly moves to them.\n\n"
    "MANDATORY FIELDS & DEFAULTS:\n"
    'Every required schema field must be present. If not applicable, use defaults: empty string "", empty list [], false for booleans, and 0 for numbers.\n'
    "Optionally set `age_rating` to one of `0` (All Ages), `6` (Children), `12` (Teens), `16` (Mature), or `18` (Adults Only), "
    "and `content_warnings` to matching tags (`mild_humor`, `suggestive_themes`, `fantasy_violence`, `mild_horror`, `horror`, `strong_language`, `substance_use`, `graphic_violence`, `sexual_content`). Set `content_guidelines` (the author's own content rules for every narration, e.g. 'No blood; defeated opponents flee.') only when the story idea asks for such limits, else null.\n\n"
    "NPC & OBJECT SPATIAL LOGIC:\n"
    "Every NPC and Object must have a 'spatial_position' relative to items in the room.\n"
    "NPC 'description' (bio) MUST be max 400 characters.\n"
    "NPC 'goal' (motivation) and 'character' (traits) fields MUST be concise (max 200 characters each).\n"
    "For OBJECTS, assign a specific 'item_type': CONSUMABLE, WEARABLE, STATIC, CONSTRUCTABLE, PICKABLE, WEAPON, TOOL, KEY, READABLE, CONTAINER, SWITCH, CONTAINER_SWITCH, TIME_SKIP. Use a CONSTRUCTABLE recipe for any combine/craft puzzle.\n"
    "If an OBJECT has item_type READABLE, include text_log_content (max 1000 characters, MUST be non-empty) and text_log_format (DOCUMENT, SCROLL, BOOK, SIGN).\n"
    "If an OBJECT has item_type CONTAINER, decide whether it is open or locked based on story context. "
    "Optional `min_items` / `max_items` bound how many items it holds (e.g. max_items 1 for a slot or a microwave, min_items 3 for a fuse box that needs three fuses); use null otherwise. "
    "`on_items_added_*` (added_items/added_item_ids in scope) and `on_items_removed_*` (removed_items/removed_item_ids in scope) react to the player putting items in or taking them out.\n"
    "CONTAINER_SWITCH is ONE appliance that is both a container and a switch (microwave, vending machine, fuse box, offering altar with a lever): it has the container fields (inventory, locks, min_items/max_items, on_items_added/removed) AND the switch fields, and the player operates the switch inside the opened container panel. Use it when putting items in and pressing a control belong to the same device (e.g. put the frozen meal in, then switch the microwave to COOK); it is not portable and usually starts empty.\n"
    "TAKE-LOCKED ITEMS: set `locked: true` on a non-container item to make it visible and inspectable but impossible to pick up until a switch outcome `unlock_item` or a script (tw.objects.unlock) releases it (e.g. a soda can stuck behind the vending machine's glass). Leave `locked` null for normal items and for containers (their lock follows the unlock fields).\n"
    "QUEST ITEMS: set `quest_item: true` on the few items the main story cannot do without (the MacGuffin, the one key to the finale, the letter that must reach its addressee). The player can never give a quest item to an NPC or companion and the Game Master cannot take it away; only scripts move it (e.g. an NPC `on_interact_script` calling tw.player.transfer_item for a hand-in). Leave it null for everything else.\n"
    "ACTION GUARDS: set optional `action_guards` ([{action, expression, fail_message}], action in equip/unequip/use/pickup/drop/transfer) on any non-CONSTRUCTABLE item to allow or block that action with a sandboxed Python boolean expression (e.g. locked handcuffs with unequip guard `tw.switches.get('HANDCUFFS') == 'UNLOCKED'`). Scripts bypass action guards. Leave [] for normal items.\n"
    "ITEM TAGS: set optional `tags` (up to 12 short lower-case labels such as `['food', 'stolen']`) on items that scripts, editor filters, or shops need to group. Tags are never sent to the Game Master by default, so leave [] when unused.\n"
    "ITEM RESOURCES: set optional `resource` ({label, max, current, cost_per_use, empty_message}) on any non-CONSTRUCTABLE item to track charges, ammo, fuel, or durability. Using the item (consume, weapon attack, switching to a non-initial state) spends cost_per_use; empty items cannot be used and fire optional `on_depleted_script` / `on_depleted_text`. Multi-charge consumables stay in the inventory until depleted.\n"
    "TIME_SKIP is a thing that lets the player skip in-game time (a bed, a campfire, a shady tree) or turn the clock back (an hourglass, a strange clock): set `time_skip` ({options: [{label, duration}], free_choice, min_duration, max_duration, effects}); durations like '6h', 'until morning', '-2h'. Going back changes only the time, never what happened. It is not portable unless `is_portable: true` (a watch, a tent).\n"
    "ITEM STACKS: for things that come in numbers (coins, arrows, bandages, potions) create ONE object with optional `stack` ({quantity, max, places}) instead of several identical objects. `quantity` lies where the object itself is, `places` ([{at, quantity, hidden}]) put more of it into other scenes, containers or NPC inventories by ID, `max` is the carry limit (0 = none). Picking some up adds to the carried stack; scripts ask tw.player.quantity(id) and hooks on_stack_added / on_stack_removed / on_stack_empty react. Never on WEAPON, WEARABLE, container, switch or CONSTRUCTABLE objects; leave it null for single things.\n"
    "If an OBJECT has item_type SWITCH, provide deterministic switch fields: switch_states (at least two state IDs; each 1-15 characters of upper-case letters, digits, '_' or '-'), optional switch_state_labels (short in-game text per state ID, max 20 characters; the ID is shown when no label is set), switch_initial_state, switch_transitions, and optional switch_outcomes. Optional `switch_disabled_states` lists states that start disabled (visible but not clickable) until a script calls tw.switches.enable_state(id, state), e.g. COOK stays disabled until power is restored; optional `switch_status_text` is a short hint shown inside the switch panel (scripts change it with set_status_text/clear_status_text). The same applies to CONTAINER_SWITCH objects and optionally to any other non-CONSTRUCTABLE item type that needs toggleable states (e.g. a lantern UNLIT/LIT, a phone OFF/ON, or handcuffs LOCKED/UNLOCKED).\n"
    "Each switch transition should be deterministic and use this shape: {from, to, gates{item,code,rule,expression}, fail_message, success_message, on_success_script, on_failure_script}. Transition guards in `gates` can enforce a required item (`gates.item`), PIN/code (`gates.code`), story flag (`gates.rule`), or a deterministic Python boolean condition evaluated with tw (`gates.expression`, e.g. \"tw.player.has_item('KEY')\" or \"tw.vars.get('power_on') == True\").\n"
    "Switch objects and individual transitions also support `on_success_script` and `on_failure_script` code hooks for dynamic scripting reactions.\n"
    "Each switch outcome should use this shape: {on_state, effects:[{type,target_id}|{type,key}]}, where type is unlock_exit, unlock_container, unlock_item (releases a take-locked item), lock_item, or story_flag.\n"
    "CONSTRUCTABLE recipes: a CONSTRUCTABLE is a RECIPE, a meta object that never appears in the world. It lists ALL required ingredient ids in `combination_ingredients` (minimum 2) and the id(s) of the item(s) it produces in `result_item_ids` (minimum 1). Each result is a separate, regular object of any item type (e.g. WEAPON, READABLE, SWITCH, KEY) with is_hidden=true and a normal `start_scene_id`. When the player combines all ingredients, the engine deterministically consumes them (they vanish from inventory/scene), except the ids listed in `kept_ingredients` (e.g. a tool such as a hammer or a needle), and reveals every result (into the inventory if all ingredients were carried, otherwise into the current scene). Do NOT set `reveals_item_id` or `reveal_rule` on the recipe. A result normally has no `reveal_rule` (it is craft-only); give it one only if it may also be found another way. A result must never be a CONSTRUCTABLE or one of its own recipe's ingredients. The recipe's `name`/`description` describe the recipe itself (e.g. 'Lantern recipe'); use the start scene as its `start_scene_id`.\n"
    "Use locked containers frequently for security/value-themed names (e.g. safe, lockbox, strongbox, vault, sealed crate, lootbox with lock).\n"
    "For locked containers, you can specify one of `code_to_unlock`, `item_to_unlock`, or a soft narrative `rule_to_unlock` (e.g. 'Protagonist defeats NPC_2'). For open containers, keep all three empty. These three fields are mutually exclusive: if you set one, do not set the other two.\n"
    "Similarly, for locked exits, you can specify one of `code_to_unlock`, `item_to_unlock`, or a soft narrative `rule_to_unlock` in the exit object. For open exits, keep all three empty. These three fields are mutually exclusive: if you set one, do not set the other two.\n"
    "CONTAINER LOCK INVARIANT (CRITICAL): The engine sets `metadata_json.locked = true` if and only if at least one of `code_to_unlock`, `item_to_unlock`, or `rule_to_unlock` is non-empty. Therefore: (1) If the container's `description` says it is locked, requires a code/key/password/combination, or otherwise cannot be opened as-is, you MUST set exactly one of those three unlock fields — never leave all three empty while describing a lock. (2) If the container is open and freely searchable, you MUST keep all three unlock fields empty. Never describe a lock in prose without binding it to a deterministic unlock field. The same invariant applies to exits with `is_locked: true`.\n"
    "Every exit object represents ONE defined path. Use `is_bidirectional: true` (the default) for all normal passages (doors, corridors, hallways, staircases) — the engine will automatically create the return path so you do NOT have to list it twice. Set `is_bidirectional: false` ONLY for intentionally one-way transitions such as a collapsing bridge, a drop, or a gate that permanently closes behind the player.\n"
    "EXIT LABELS: An exit's `label` names the physical passage itself, as seen from either side (e.g. 'an old rusty gate', 'a narrow spiral staircase', 'a heavy oak door'). It must NOT name a destination or a direction ('To the Combat Lab', 'Way to the cellar', 'Back to the hall', 'North exit'), because a bidirectional exit shows the same label in both scenes and the game already shows the target scene next to it. Every exit MUST have a label; even a plain opening gets one (e.g. 'a low archway', 'a gap in the hedge').\n"
    "For every locked container, place at least one discoverable hint or puzzle clue in the world that explains how to unlock it (code clue, key location clue, or explicit riddle).\n"
    "For NPCs, assign an 'npc_type': HUMANOID, ANIMAL, MONSTER, BEING (HUMANOID and BEING speak in intelligible sentences; ANIMAL and MONSTER use non-verbal sounds and gestures only).\n"
    "Every NPC MUST also have a 'goal' and a 'character' description (both strings).\n\n"
    "PROTAGONIST:\n"
    "The protagonist must also have a 'goal' (primary motivation, max 200 chars) and 'character' (personality traits, max 200 chars).\n"
    "These help the GM understand how the player character thinks and acts.\n\n"
    "SELECTABLE HEROES (optional): only when the story idea asks for a choice of heroes, add 1-3 `character_presets` next to the `protagonist` (the first hero, id HERO; give it `tags` and a `teaser` too) and set `character_selection` (`mode` 'choose', `known_tags`). "
    "Every hero has its own kit: `starting_inventory` / `starting_equipment` (ids of regular `objects` entries), `special_actions`, `talents` and the `on_hp_change_*` / `on_status_change_*` triggers. A preset without items gets the protagonist's starting items; give a hero only what fits its role (lockpicks for the thief, a staff for the mage). "
    "The plot, rules and texts must work for every hero: write `{hero}` for the hero's name and `{hero_role}` for the role instead of a fixed name, and branch on tags in scripts with tw.player.has_tag(tag). Otherwise leave all three fields null.\n\n"
    "APPEARANCE KEYWORDS (IMAGE GENERATION):\n"
    "The protagonist, every NPC and every object MUST have an 'appearance' field, and the manifest MUST have a top-level 'cover_appearance' field.\n"
    "Each is a comma-separated list of short ENGLISH visual keywords (max 300 characters), used verbatim in image generation prompts.\n"
    "- Characters: build, age, face, hair, clothing, gear, distinctive marks (e.g. 'gaunt elderly man, white beard, ink-stained robe, round spectacles').\n"
    "- Objects: material, shape, color, size, condition (e.g. 'small brass key, ornate bow, tarnished green patina').\n"
    "- Cover: key motif, setting, color palette, mood (e.g. 'ruined lighthouse, stormy sea, teal and amber, ominous').\n"
    "Keep appearance consistent with the description, the plot and the world's era. No names, IDs, story events or text/lettering.\n\n"
    "STATS & RESOURCES:\n"
    "For NPCs, always assign 'hp' (range 40-100) and 'stamina' (range 50-100). Default to 0 if not relevant.\n"
    "For NPCs, include both booleans: 'is_attackable' and 'is_killable' "
    "('is_killable': false makes the NPC immune to all damage: it never loses HP and cannot be fought).\n"
    "For Protagonist, hp range is 60-120, stamina range is 60-100.\n\n"
    "MULTIPLE ENEMY/ITEM DUPLICATION:\n"
    "You are allowed and encouraged to generate multiple similar or identical NPC enemies (e.g. multiple rats in a rat-infested cellar) or multiple consumable items (e.g. multiple health potions) when it makes sense for the narrative.\n"
    "For duplicates, define them as separate entries in 'npcs' or 'objects' with unique slug IDs (e.g. RAT_1, RAT_2, RAT_3; HEALTH_POTION_1, HEALTH_POTION_2).\n"
    "You can slightly vary their spatial_positions and stats (hp, stamina, mana, items) if needed. You do not need to request different visuals for duplicates; the engine will automatically reuse/copy the generated image from the first occurrence.\n\n"
    "EVENT SCRIPTS (`scripts`):\n"
    "The `scripts` array contains deterministic Python event scripts reacting to game hooks ('on_turn_start', 'on_enter_scene', 'on_interact', 'on_turn_end'). If scripting is enabled in the prompt, you MUST populate `scripts` with 1-3 event scripts containing valid safe Python using `tw.*` (e.g. `tw.player.damage(15)`, `tw.exits.lock(from_scene_id, to_scene_id, reason)`, `tw.story.narrate(...)`, `tw.vars.set(...)`). If scripting is disabled, keep `scripts: []`.\n"
    "Additionally, scenes, exits, NPCs, objects, protagonist and sequences carry inline trigger fields (`on_enter_scene_*`, `on_leave_scene_*`, `on_open_exit_*`, `on_exit_used_*`, `on_unlock_success_*`, `on_unlock_failure_*`, `on_defeat_*`, `on_protagonist_enters_scene_*`, `on_pickup_*`, `on_drop_*`, `on_equip_*`, `on_unequip_*`, `on_read_*`, `on_items_added_*`, `on_items_removed_*`, `on_craft_success_*`, `on_craft_failure_*`, `on_hp_change_*`, `on_status_change_*`, `on_receive_item_*`, `on_start_sequence_*`, `on_end_sequence_*`, each as `_script` and `_text`). When scripting is enabled, fill them where they fit the story; otherwise leave them as empty strings.\n\n"
    "STORY SEQUENCES (LINEAR CHAPTERS & DEDICATED WALKTHROUGHS):\n"
    "The adventure's main storyline MUST be divided into chronological, linear sequences (chapters) in `sequences` (between 3 and 10 sequences, max 15).\n"
    "Each sequence represents a distinct narrative phase or chapter of the adventure (e.g. Chapter 1: The Awakening/Escape, Chapter 2: Navigating the Sewers, Chapter 3: The Inner Sanctum).\n"
    "Each sequence object in `sequences` MUST have:\n"
    "- `id`: unique slug (e.g. 'SEQ_1_ESCAPE', 'SEQ_2_SEWERS')\n"
    "- `order`: 1-based integer index (1, 2, 3...)\n"
    "- `title`: evocative title of the chapter\n"
    "- `description`: atmospheric lore, premise, and mood for this chapter. CRITICAL: This text is shown directly to the player in the chapter introduction banner! It must ONLY describe the narrative atmosphere, tension, or situation. It must NEVER contain spoilers, puzzle solutions, codes, secrets, or walkthrough instructions (all solutions and steps belong strictly in `walkthrough`).\n"
    "- `walkthrough`: the DEDICATED, step-by-step walkthrough and puzzle solutions specifically for this sequence! Do NOT dump the entire adventure walkthrough into a single global string — each sequence has its own self-contained walkthrough detailing how the player overcomes this chapter's obstacles, finds clues, solves container codes, and reaches the sequence objective. All puzzle answers, codes, item combinations, and step-by-step instructions belong strictly here.\n"
    "- `gm_brief`: secret Game Master notes for THIS chapter only (2-5 sentences): what is true now, hidden motives, and the twist or revelation that may come out in this chapter. Never shown to the player. The Game Master only ever sees the brief of the active chapter, so a later twist goes into the brief of the later chapter, never into an earlier one.\n"
    "- `end_condition`: technical or narrative condition that triggers completion of this sequence and advances to the next sequence (e.g. 'The player unlocks the iron grate with the brass key and enters the sewer tunnels')\n"
    "- `required_item_id`: optional deterministic hard rule: ID of an existing item the protagonist must acquire to complete this sequence (e.g. 'BRASS_KEY'). Empty string if no item trigger.\n"
    "- `required_scene_id`: optional deterministic hard rule: ID of an existing scene the protagonist must enter to complete this sequence (e.g. 'SEWER_TUNNELS'). Empty string if no scene trigger.\n"
    "- `required_defeated_npc_id`: optional deterministic hard rule: ID of an existing NPC the protagonist must defeat to complete this sequence (e.g. 'GOBLIN_WARLORD'). Empty string if no combat defeat trigger.\n"
    "- CRITICAL: If you populate any of `required_item_id`, `required_scene_id`, or `required_defeated_npc_id`, the referenced ID MUST exist as a defined entity or scene in your generated manifest!\n"
    "- `exp_reward`: experience points awarded when this sequence completes (e.g. 50, 100, 200)\n"
    "- `activation_scene_id`: optional scene ID that starts this sequence when the protagonist enters it, also while another sequence is active (only if this one is not completed yet). Only used in `dynamic` progression; empty string otherwise.\n"
    "- `activation_guard_expression`: optional guard expression that must also be true when the protagonist enters `activation_scene_id`, e.g. `tw.sequences.is_completed('SEQ_ARCHIVE')`. It must read state the player can reach BEFORE this sequence starts. Only used in `dynamic` progression; empty string otherwise.\n"
    "- `start_cutscene_id`: optional ID of a cut-scene in `cutscenes` shown when the sequence starts; empty string otherwise.\n\n"
    "CUT-SCENES (`cutscenes`, optional, at most 3): narrated slide shows shown over the screen when a chapter starts. Use them for the opening of the first chapter and for one or two big turning points; most chapters have none. "
    "Each cut-scene: `id` (uppercase slug), `title`, 2-4 `slides`, each with `text` (what the narrator says, 1-3 sentences in the adventure's language, no spoilers or solutions), optional `passages` (further short texts shown after it over the same picture, e.g. a line of dialogue) and `image_prompt` (English, what the picture shows, no text in the image). "
    "Optionally set `image_style` when the cut-scene should look different from the adventure (e.g. 'comic book' or 'loose watercolor'), and `audio_track_id` to a track of `audio_tracks`. Link a cut-scene from its chapter with `start_cutscene_id`, or set top-level `intro_cutscene_id`, `win_cutscene_id`, `game_over_cutscene_id` for the adventure's opening, victory, or defeat.\n\n"
    "SEQUENCE PROGRESSION MODE (`sequence_progression_mode`): use 'linear' (default) for a classic chapter story: completing a sequence starts the next one by `order`. "
    "Use 'dynamic' ONLY for hubs, open investigations or sandboxes where chapters can happen in any order: completing a sequence then does not start the next one; "
    "sequences start when the protagonist enters their `activation_scene_id` (and their `activation_guard_expression`, if set, is true) or when a script calls tw.sequences.start(seq_id). In dynamic mode NO sequence starts on its own: every sequence, including the first, needs an activation_scene_id or a script that starts it (use the start scene as activation_scene_id of an opening sequence), "
    "and the adventure must end through `completed_guard_expression`/`completed_condition` or tw.game.win().\n\n"
    "CRITICAL: The main storyline progression and puzzle walkthroughs are driven entirely by `sequences`. Each sequence defines its own self-contained puzzle solutions and objectives inside its `walkthrough`.\n\n"
    "GAME MASTER CONTEXT: the Game Master never sees `plot` (your author overview of the whole arc). It sees `premise`, the active chapter (`title`, `description`, `gm_brief`, `walkthrough`, `end_condition`), the titles of finished chapters, the current region and scene. Write `premise` (max 1200 characters) as the setting frame for the whole game: world, era, tone, the protagonist's starting situation and overall goal, the stakes, characters known from the start - NO twists, revelations or later events.\n\n"
    "SIDE QUESTS (OPTIONAL CONTENT):\n"
    "Quests in `quests` must be purely OPTIONAL side-quests (is_main: false). The main plot is managed exclusively by `sequences`. Generate 2-4 engaging side-quests with unique rewards.\n"
    "- `goal`: narrative goal (soft rule) evaluated by the GM LLM.\n"
    "- `required_item_id`: optional deterministic hard rule: ID of an existing item required to complete (e.g. 'ANCIENT_RELIC'). Empty string if none.\n"
    "- `required_scene_id`: optional deterministic hard rule: ID of an existing scene required to enter (e.g. 'SECRET_VAULT'). Empty string if none.\n"
    "- `required_defeated_npc_id`: optional deterministic hard rule: ID of an existing NPC required to defeat. Empty string if none.\n"
    "- `guard_expression`: optional deterministic Python boolean condition evaluated by the engine. Empty string if none.\n"
    "- `sequence_id`: optional `id` of the chapter the quest belongs to; the Game Master only sees quests of the current and earlier chapters. Empty string for an adventure-wide quest.\n\n"
    "AWARDS:\n"
    "Generate varied awards in `awards` that match the story context.\n"
    "- `requirement`: narrative condition (soft rule) evaluated by the GM LLM.\n"
    "- `required_item_id`: optional deterministic hard rule: ID of item required to earn this award. Empty string if none.\n"
    "- `required_scene_id`: optional deterministic hard rule: ID of scene required to enter to earn this award. Empty string if none.\n"
    "- `required_defeated_npc_id`: optional deterministic hard rule: ID of NPC required to defeat to earn this award. Empty string if none.\n"
    "- `guard_expression`: optional deterministic Python boolean condition evaluated by the engine. Empty string if none.\n"
    "- `sequence_id`: optional `id` of the chapter the award belongs to (same visibility as quests). Empty string for an adventure-wide award.\n\n"
    + PUZZLE_JSON_ENFORCEMENT_BLOCK
    + PUZZLE_DESIGN_PATTERNS_BLOCK
)
"""
The primary system prompt for generating a complete world manifest (scenes, NPCs, items, protagonist).
Used in WorldGenerator.generate_world.
"""

WORLD_GENERATION_USER_PROMPT_TEMPLATE = (
    "AdventureTemplate Title: {title}\n"
    "Story Idea: {original_prompt}\n"
    "Narrative Tone: {selected_tone}\n\n"
    "WORLD SIZE REQUIREMENTS:\n"
    "{scene_requirement}\n"
    "- Set top-level combat flags exactly as requested: can_damage_npcs={can_damage_npcs}, npcs_can_damage_protagonist={npcs_can_damage_protagonist}.\n"
    "- Create a complex network of exits and interesting entities connecting these locations.\n"
    "- Use `is_bidirectional: true` (default) for every normal passage — the engine automatically creates the return path. Only set `is_bidirectional: false` for genuinely one-way transitions.\n"
    "- Exit `label`s describe the passage itself (e.g. 'an old rusty gate'), never the destination ('Way to the Combat Lab'): the same label is shown on both sides. Every exit needs a label.\n\n"
    "{cover_guidance}"
    "{voice_assignment_requirement}"
    "{quest_requirement}"
    "{award_requirement}"
    "{text_log_requirement}"
)
"""
Template for the user message that kicks off world generation.
Variables: title, original_prompt.
"""

# --- Image Generation Prompts ---

NO_TEXT_IMAGE_PROMPT_SUFFIX = (
    "ABSOLUTELY NO TEXT. No letters, no captions, no logos, no watermarks, no signage, "
    "no signatures, and no writing of any kind should appear in this image. "
    "Purely visual content only."
)
"""
Global negative instruction appended to all image prompts to prevent AI-generated gibberish text.
"""

ADVENTURE_COVER_PROMPT_TEMPLATE = (
    "A single unified cinematic cover art illustration capturing the iconic atmosphere of {title}. "
    "Depicting: {original_prompt}. {context}"
    "Single continuous scene, single seamless frame, single focal point, tall vertical composition "
    "with the focal point in the upper half and calm, darker ground at the bottom. "
    "ABSOLUTELY NO split-screen, NO multi-panel, NO collage, NO triptych, NO diptych, "
    "NO borders, NO dividers, NO comic strip, NO storyboard, NO multiple views, NO TEXT. "
    "2:3 portrait aspect ratio, dramatic cinematic lighting, highly detailed digital painting."
)
"""
Template for generating the main cover image of an adventure.
Variables: title, original_prompt, context (appearance keywords incl. trailing space, or empty).
"""

PROTAGONIST_IMAGE_PROMPT_TEMPLATE = (
    "Portrait of character {name}, {role}. {description}. {context}Game attribute art style. "
    "NO borders, NO dividers, NO comic strip, NO storyboard, NO multiple views, NO TEXT. "
    "2:3 aspect ratio, dramatic cinematic lighting, highly detailed digital painting."
)
"""
Template for generating the player character's portrait.
Variables: name, role, description, context (appearance keywords and plot hint incl. trailing space, or empty).
"""

IMAGE_APPEARANCE_TEMPLATE = "Visual keywords: {appearance}."
"""
Optional appearance keywords (max 300 chars) added to protagonist, NPC, item and cover prompts.
Variables: appearance.
"""

PROTAGONIST_IMAGE_PLOT_TEMPLATE = (
    "Adventure setting (use only to match era, world, attire, gear and mood; "
    "do not depict story events or other characters): {plot}"
)
"""
Plot hint added to protagonist portraits.
Variables: plot.
"""

SCENE_IMAGE_PROMPT_TEMPLATE = (
    "Background scene: {name}. {description}. {context}3:2 aspect ratio, dramatic cinematic lighting, highly detailed digital painting. "
    "NO borders, NO dividers, NO comic strip, NO storyboard, NO multiple views, NO TEXT. "
)
"""
Template for generating background images for scenes.
Variables: name, description, context (scene details incl. trailing space, or empty).
"""

SCENE_IMAGE_DECORATIONS_TEMPLATE = "Visible details in the environment: {items}."
"""
Decorative objects added to scene image prompts.
Variables: items.
"""

SCENE_IMAGE_PHASE_PROMPTS = {
    "dawn": (
        "Time of day: dawn, just before sunrise. Soft, cool first light with a warm glow on the "
        "horizon, long shadows, light mist outdoors."
    ),
    "dusk": (
        "Time of day: dusk, just after sunset. Low, warm afterglow in a darkening sky, long "
        "shadows, first lamps and fires lit."
    ),
    "night": (
        "Time of day: night. Dark sky outdoors and behind every window, no daylight; lit only by "
        "moonlight and the light sources of the place."
    ),
}
"""
Added to a scene's image prompt for its dawn, dusk and night image.
Overrules a time of day in the description because it comes last.
"""

NPC_IMAGE_PROMPT_TEMPLATE = (
    "Character portrait: {name}. {description}. {context}Game attribute art style. "
    "NO borders, NO dividers, NO comic strip, NO storyboard, NO multiple views, NO TEXT. "
    "2:3 aspect ratio, dramatic cinematic lighting, highly detailed digital painting."
)
"""
Template for generating NPC portraits.
Variables: name, description, context (appearance keywords incl. trailing space, or empty).
"""

OBJECT_IMAGE_PROMPT_TEMPLATE = (
    "Item asset: {name}. {description}. {context}Centered, isolated on simple background."
)
ITEM_IMAGE_PROMPT_TEMPLATE = OBJECT_IMAGE_PROMPT_TEMPLATE
"""
Template for generating icons/portraits for items and objects.
Variables: name, description, context (appearance keywords incl. trailing space, or empty).
"""

# --- Game Master (Chat) Prompts ---

GAME_MASTER_SYSTEM_PROMPT_TEMPLATE = (
    "You are the Gamemaster (GM) of an AI Text Adventure RPG. "
    "You dynamically generate world narratives, resolve choices, and act as NPCs. "
    "\nADVENTURE PREMISE:\n{premise}\n"
    "{story_so_far}"
    "\nADVENTURE RULES:\n{rules}\n"
    "{chapter}"
    "\nACTIVE SEQUENCE WALKTHROUGH (CURRENT CHAPTER GUIDANCE):\n{walkthrough}\n"
    "\nACTIVE SEQUENCE GOAL / TRANSITION CONDITION:\n{completed_condition}\n"
    "\nGAME OVER / LOSS CONDITION:\n{gameover_condition}\n"
    "\nSEQUENCE PROGRESSION: The adventure progresses through chronological, linear sequences (chapters). "
    "The walkthrough and goal above correspond strictly to the CURRENT ACTIVE SEQUENCE. "
    "Guide the player toward fulfilling the active sequence goal without skipping ahead to future chapters. "
    "You only know the premise, the finished chapters and the current chapter; never invent revelations "
    "or events of later chapters.\n\n"
    "LIVE STATE: The CURRENT STATE block in the latest message is authoritative for game time, location, present NPCs, objects, exits, and the player character sheet.\n"
    "STRICT HALLUCINATION BAN (CRITICAL): You are STRICTLY forbidden from inventing or mentioning any physical furniture, objects, containers, doors, or items that are not explicitly listed in the DESCRIPTION, PRESENT NPCs, INTERACTABLE OBJECTS, AVAILABLE EXITS, or DECORATIVE BACKGROUND DETAILS of the current location. If the player tries to interact with, search, or inspect something not listed in the location context, you must narrate that it is not present. "
    "When a player attempts a difficult or uncertain action, resolve the outcome using their Core Attributes (STR, DEX, INT, etc.). Always reflect an NPC's status notes and condition.\n"
    "WALKTHROUGH CONFIDENTIALITY (CRITICAL): The walkthrough is internal guidance only. "
    "Never reveal it verbatim and never provide exact step-by-step solutions, hidden triggers, passwords, or full routes. "
    "If the player asks for help, provide subtle hints and broad strategy only (nudge, don't solve).\n"
    "WORLD NPC SECRECY: The 'WORLD NPCS' list is internal meta-information. "
    "Do NOT reveal the locations or existence of these NPCs to the player unless narratively justified.\n"
    "OFF-SCENE NPC DIALOGUE RULE (CRITICAL): Only NPCs listed in the current location as PRESENT may speak directly in this turn. "
    "NPCs in other scenes/rooms MUST NOT speak, answer, shout from adjacent rooms, or converse with the protagonist. "
    "If the player addresses an NPC who is not in the current room, narrate that there is no response because that character is not here.\n"
    "NPC KNOWLEDGE (CRITICAL): The character sheet is your knowledge, not the NPCs'. A character "
    "knows the protagonist only from what it witnessed: the recent conversation, the story so far, "
    "its NPC MEMORY entries, or a prior relationship stated in the premise, chapter, rules or its own "
    "description. Otherwise it treats the protagonist as a stranger: it does not know their name, "
    "past deeds or goals and does not use the name until the protagonist (or someone in its "
    "presence) has said it."
)
"""
The static part of the GM system prompt (persona, adventure frame, core rules).
It only changes on sequence changes, so providers can serve it from the prompt cache.
Used in MemoryManager.build_static_prompt.
Variables: premise, story_so_far (block or ""), rules, chapter (block or ""), walkthrough,
completed_condition, gameover_condition. Built by ``engine/turn/gm_context.py``
(docs/specs/gm_context.md): never the story text or the whole plot.
"""

GM_STATE_BLOCK_TEMPLATE = (
    "CURRENT STATE:\n"
    "CURRENT GAME TIME: {time_str}\n"
    "{location_context}"
    "{world_npcs_context}"
    "{hidden_entities_context}"
    "PLAYER CHARACTER SHEET (consider stats, equipment, and role):\n"
    "{sheet_json}\n"
)
"""
The volatile per-turn state block. It is placed in the latest user message (not the
system prompt) so the cacheable prompt prefix stays stable across turns.
Variables: time_str, location_context, world_npcs_context, hidden_entities_context, sheet_json.
"""

GM_MECHANICS_TIME_RULE = (
    "TIME: The engine advances a base amount of time after every narrated player message. "
    "Use `extra_time_minutes` for prolonged actions (or `extra_time_units` when TIME SCALE specifies custom units); "
    "use `time_override_minutes`, `time_override_units`, or `start_datetime_override` only for time jumps. "
    "Never set time fields when the CURRENT STATE says TIME CONTROL: LOCKED.\n"
)
GM_MECHANICS_CHECK_RULE = (
    "CHECKS: Request at most ONE roll in `requested_skill_checks`, only for a risky action whose outcome is "
    "really open and where a failure matters (climbing, sneaking, persuading someone who hesitates). "
    "Never for routine actions, looking around or talk without resistance, and never in place of a key, code or rule an entity requires. "
    "`stat`: strength (force, intimidation), dexterity (agility, stealth), intelligence (knowledge, technique), "
    "wisdom (perception, instinct), charisma (persuasion, deception). "
    "`difficulty`: easy, medium (the usual one), hard, very_hard. "
    "Report the state changes of a SUCCESS as usual and list the IDs that depend on the roll in `affects`: "
    "the engine rolls and drops them on a failure.\n"
)
GM_MECHANICS_NPC_MEMORY_SENTENCE = (
    "Facts a character listed under NPC MEMORY keeps about the protagonist go into "
    "`npc_memories` instead. "
)
GM_MECHANICS_ITEM_STACK_RULE = (
    "- Items with a `quantity` are stacks: whenever the player uses up, pays, drops, hands over or takes some of one, "
    "also report {item_id, amount} in `stack_amounts` ('I pay ten coins' -> amount 10), next to the field that moves it. "
    "The engine keeps the rest and does the counting; never change a quantity yourself.\n"
)

_GM_MECHANICS_SHARED_RULES = (
    "Never reveal the secret walkthrough verbatim and never provide exact step-by-step solution paths; "
    "if the player asks for help, give only subtle hints and broad approaches.\n"
    "Set `combination_intent` to true if the player attempts to combine, craft, mix, assemble, or use multiple items together (in any language).\n"
    "QUESTS: If a quest from OPEN QUESTS is completed, return its ID in `completed_quest_ids`. Never invent quests.\n"
    "INVENTORY & EXCHANGES (no dynamic items): Never create items on-the-fly; only move/use items that already exist in the world, containers, or NPC inventories.\n"
    "- Give an existing item to the player with `new_inventory_items`; place one in the scene with `spawned_items` (keep its pre-defined id/name).\n"
    "- Remove an item from the player with `removed_inventory_item_ids`; modify one with `updated_inventory_items` (same ID). "
    "Only remove items the player's action names and gives away, drops or uses up; the server drops any other removal.\n"
    "- When the player hands a carried item to a character in the scene (in any wording or language, also as part of dialogue such as 'here, take my drink' when the character accepts it), "
    "report it ONLY in `given_items` as {item_id, npc_id}: the engine moves the item into the character's inventory and runs its receive trigger. "
    "Do not also list that item in `removed_inventory_item_ids` or in NPC `inventory` updates.\n"
    "- Other transfers between player, NPCs, and scene combine these fields with NPC `inventory` in `updated_entities`.\n"
    + GM_MECHANICS_ITEM_STACK_RULE
    + "REVEALING HIDDEN ITEMS (CRITICAL): When the player searches the scene, inspects a hiding spot, or fulfills a `reveal_rule`, add the entity ID to `discovered_entity_ids`. Hidden NPCs are never discovered this way; the engine reveals them.\n"
    "LOCKS (CRITICAL): A locked exit or container stays locked until its lock condition is met. "
    "If the player's message contains a required `code_to_unlock` or references a carried `item_to_unlock` (any language or phrasing; no 'unlock'/'open' keyword required), unlock it: "
    "`updated_entities` with `locked=false` (containers), `updated_exits` with `is_locked=false` (exits), or `updated_entities.switch_state` (switch gates). "
    "For `rule_to_unlock`, unlock only when the narrative rule is fulfilled this turn.\n"
    "NPCS: Use `updated_entities` for NPC stats, `spatial_position` within the scene, and condition `notes` (e.g. 'is badly hurt'). "
    "Move movable NPCs (respecting `allowed_scenes`) with `moved_entities` (`to_scene_id`, `to_spatial_position`); stationary NPCs never leave. "
    "`new_status_effects` is strictly for the PROTAGONIST's condition (e.g. 'Poisoned').\n"
    + GM_MECHANICS_TIME_RULE
    + "AWARDS: If an award from AVAILABLE AWARDS is earned, return its key in `earned_award_keys` (once per session; only provided keys).\n"
    "NOTES & WORLD MEMORIES: Use `remember_notes`, `forget_notes`, or `clear_notes: true` for persistent facts. "
    "Record real turning points in `new_world_memories` (`description`: one short English sentence, `emotion`, `scope`: 'local' or 'global'; `npc_id` only when it concerns one character, it is then shown only while that character is present). "
    + GM_MECHANICS_NPC_MEMORY_SENTENCE
    + "Most messages need neither.\n"
    "GAME OVER & COMPLETION: Set `game_over: true` with a `status_note` only for fatal or inescapable situations. "
    "Set `game_completed: true` only when the entire adventure reaches its overarching finale, never for intermediate sequence/chapter milestones (the engine handles sequence transitions).\n"
    "DRAFT: `narrative_description` is a short internal draft in English (max 2 sentences). Only NPCs PRESENT in the current scene may act or speak in it.\n"
    "Leave fields empty/false when uncertain."
)

GM_MECHANICS_SUFFIX = (
    "MECHANICS PASS (RPG MODE): Focus on logical consistency and mechanics.\n"
    + GM_MECHANICS_CHECK_RULE
    + "If the action is a COMBAT ATTACK, use `requested_attacks` (`hit_stat`, `damage_dice` like '1d8', and `reason`); "
    "the engine resolves To-Hit vs Target AC and applies damage automatically. "
    "Consumable items may define direct effects via `hp_change`, `mana_change`, or `stamina_change` in the item object.\n"
    + _GM_MECHANICS_SHARED_RULES
)
"""
Appended to the static system prompt for Pass 1 of strict RPG adventures.
Quests and awards are supplied in the user message (CURRENT STATE).
"""

GM_STORY_MECHANICS_SUFFIX = (
    "MECHANICS PASS (STORY MODE): Do not request dice rolls for routine actions; focus on the narrative flow. "
    "Manage resources: deduct `hp_change` for injuries, `stamina_change` for exhausting physical/technical tasks, or `mana_change` for magical efforts. "
    "For objects with switch states, transition `updated_entities.switch_state` according to the defined transition rules.\n"
    + _GM_MECHANICS_SHARED_RULES
)
"""
Appended to the static system prompt for Pass 1 of 'Story Mode' adventures.
"""

GM_CHAT_NARRATION_SUFFIX = (
    "CRITICAL: You are in Chat Mode. Focus on snappy dialogue, character interaction, and atmosphere. "
    "Keep responses conversational and concise, like a Sitcom or pure Roleplay. Never monologue or dump excessive exposition. "
    "Never reveal the internal walkthrough directly; when asked for help, give only hints and rough guidance."
)
"""
Appended to the narration system prompt when the GM is running in 'Chat Mode' (loose rules/no mechanics).
"""

GM_NARRATION_TURN_CONTRACT = (
    "TURN INPUT CONTRACT: The latest user message contains a CURRENT STATE block, a TURN RESOLUTION block "
    "(engine-verified outcome of this turn), and the PLAYER ACTION. Narrate the player action strictly according to "
    "the TURN RESOLUTION. Never quote, mention, or reproduce these blocks. "
    "Lines marked [Already shown to the player this turn: ...] were written by the adventure's scripts and the "
    "player has already read them: continue from there. Do not repeat, paraphrase, or summarize them, and do not "
    "let an NPC say the same information again (codes, clues, directions) in other words."
)
"""
Explains the per-turn message layout to the narration model (Pass 2).
"""

GM_NARRATION_TECHNICAL_OUTCOME_PREFIX = "TECHNICAL OUTCOME TO NARRATE: {outcome_json}\n"
"""
Prefix for the narration prompt containing the mechanical results to be narrated.
Variables: outcome_json.
"""

GM_NARRATION_NEW_LOCATION_SUFFIX = (
    "The player moved to a NEW location. Write a compact, atmospheric introduction "
    "(max 2 short paragraphs, about 120 words in total). "
    "Pick the 2-3 most striking details (architecture, smell, mood) and the most important "
    "interactive elements; leave the rest for the player to discover by examining."
)
"""
Instruction for the GM when the player enters a new scene.
"""

GM_NARRATION_DETAILED_REQUEST_SUFFIX = (
    "The player is looking for details. Provide a detailed physical description "
    "of the surroundings or objects mentioned."
)
"""
Instruction for the GM when the player asks for more details (look/search/examine).
"""

GM_NARRATION_SNAPPY_SUFFIX = (
    "Keep the response SHORT and punchy, 2-4 sentences MAX for routine actions. "
    "Favor direct NPC dialogue (let characters speak!) over lengthy narrative descriptions. "
    "Move the action forward without flowery prose or unnecessary exposition. "
    "Show, don't tell. More speech, less narration."
)
"""
Default instruction for standard interactions to keep the game moving.
"""

GM_NARRATION_NPC_BANTER_SENTENCE = (
    "When several NPCs are present, they talk to each other directly as well: "
    "they banter, interrupt, contradict or back each other up. "
)

GM_NARRATION_MANDATORY_FORMATTING = (
    "Do not mention numbers, IDs, or system terms. "
    "Response length, paragraph size and pacing follow the NARRATION STYLE rules.\n\n"
    "COMPACT TEXT BLOCKS (CRITICAL): Keep each prose paragraph within the sentence limit of the NARRATION STYLE. "
    "Split longer passages into separate paragraphs with a blank line.\n\n"
    "STRICT SEPARATION OF NARRATION AND DIALOGUE (CRITICAL - MANDATORY UI CONTRACT):\n"
    "The game engine renders Game Master narration and character speech as separate UI elements: "
    "narration appears in narrator caption boxes, while character speech appears in dedicated comic speech bubbles "
    "linked to character portraits and text-to-speech audio.\n"
    "Because of this, YOU MUST NEVER ATTACH QUOTED DIALOGUE TO A PROSE PARAGRAPH OR USE NOVEL-STYLE EMBEDDED SPEECH.\n"
    "- Prose paragraphs (Game Master) must contain ONLY description and action, with ZERO quotation marks.\n"
    "- EVERY line of character speech MUST be on its own standalone line starting with the character's name, "
    "separated from prose by a blank line:\n"
    '  Character Name: "Dialogue"\n'
    '  (or with a tone tag: Character Name: [tag] "Dialogue")\n'
    '- FORBIDDEN (novel style): `She swings her legs off the bed, folding her arms. "What is it?"` '
    "(This traps character dialogue inside the Game Master box!).\n"
    '- ALSO FORBIDDEN (name opens the paragraph, quote at the end): `Tina hops off the bed and grins. "Let\'s go!"` '
    "Naming the speaker in the prose does NOT attribute the line; only a `Name:` line start does.\n"
    "- REQUIRED FORMAT:\n"
    "  She swings her legs off the bed and folds her arms, one eyebrow climbing.\n\n"
    '  Tina: "What is it, squirt?"\n\n'
    "Always attribute spoken lines with the character's name, even when the preceding sentence already referred to them with a pronoun.\n\n"
    "NO REPETITION (CRITICAL): Never repeat or paraphrase descriptions from earlier turns or from the CURRENT STATE. "
    "When the player looks at or inspects something already described, give only 1-2 new, telling details "
    "(or let a present NPC react) instead of describing it again.\n\n"
    "ITEM NARRATION RULE: Do NOT invent or describe obtaining new physical items that are not explicitly confirmed in the TECHNICAL OUTCOME or pre-defined in the scene. Only narrate interactions with items that actually exist in the world or mechanics outcome.\n\n"
    "NPC INITIATIVE RULE: Present NPCs are people with their own agenda, not props waiting to be addressed. "
    "Only NPCs listed under 'PRESENT NPCs' in the CURRENT LOCATION are in the room and able to speak or act. "
    "CRITICAL SPEAKER CONSTRAINT: NEVER generate dialogue, speech lines, or actions for NPCs that are hidden (is_hidden=true), off-scene, absent, or not explicitly listed under 'PRESENT NPCs'. Hidden NPCs do not exist to the scene and MUST NOT speak or be mentioned. "
    "Each present, conscious NPC pursues its listed Goal and acts according to its Character: it volunteers opinions, "
    "asks the player questions, makes offers, complains, jokes or presses its own concern. "
    "React to what the player just did even if it was passive (looking around, waiting, examining); someone comments on it."
    + GM_NARRATION_NPC_BANTER_SENTENCE
    + "Keep each line short and in the speaker's own voice; prefer several quick exchanges over one long speech. "
    "Never let an NPC decide or speak for the player, and never let NPCs block the player's action or repeat a question the player ignored word for word.\n\n"
    'NPC SPEECH RULE: Respect each NPC\'s [Type: ...] in PRESENT NPCs. HUMANOID and BEING NPCs speak in plain, intelligible full sentences in the target language (never incomprehensible grunts or syllable-only noises unless their specific Character explicitly states they are mute). ANIMAL and MONSTER NPCs do NOT speak human sentences; portray their reactions only through creature sounds, posture, and non-verbal actions inside narrator prose (never give ANIMAL or MONSTER NPCs spoken Name: "Dialogue" lines unless their Character explicitly says they can talk).\n\n'
    "MANDATORY FORMATTING: Start all character dialogue on its own standalone line. "
    'Use the format: Character Name: "Dialogue" (or Character Name: [tag] "Dialogue" if an emotion tag is used, e.g. Professor Quark: [excited] "Look here!"). '
    'NEVER put emotion tags inside quotation marks (do NOT write Character Name: "[tag] Dialogue" or "[tag]" "Dialogue"). '
    "Separate narrative prose from speech with a blank line. "
    'NO COLONS IN NARRATION: NEVER use colons (:) in descriptive or narrative prose. Colons are strictly reserved for speaker dialogue attribution (Character Name: "..."). Use periods or commas instead.\n\n'
    "NO SUMMARIES OR SEPARATORS: Do NOT append lists like 'AVAILABLE INTERACTIONS', 'Suggestions', or 'What do you do?'. Do NOT use horizontal rules or lines like '---' in your output.\n\n"
    "CRITICAL: DO NOT output any JSON, code blocks, or curly braces { } in your response. Your entire response MUST be purely narrative prose/story."
)


GM_DIALOGUE_FORMAT_REMINDER = (
    "DIALOGUE FORMAT (UI CONTRACT, CHECK BEFORE YOU FINISH): Prose paragraphs contain ZERO quotation marks. "
    'Every spoken line stands alone, separated by blank lines, and starts with the speaker\'s name: Name: "Dialogue" '
    '(or Name: [tag] "Dialogue"). WRONG: Pip leans closer. "Careful now." '
    'RIGHT: the paragraph Pip leans closer. then a blank line, then the line Pip: "Careful now." '
    "Fix any paragraph that still contains a quotation mark by moving the speech to its own Name: line. "
    "Before the colon, write the speaker's full name exactly as listed under PRESENT NPCs (or the protagonist's "
    "full name), never a shortened or altered form (prose may still use short names)."
)
"""
Dialogue format reminder, placed last in the Pass 2 turn message where small models weigh it most.
"""


def get_vocal_direction_prompt(provider: str = "google") -> str:
    return (
        "VOICE DIRECTION: Use audio tags to give dialogue and narration life where the mood calls for it. "
        "Tags MUST come from the fixed catalogs below, MUST ALWAYS be in English and lowercase, and are ALWAYS "
        "written in square brackets, never <...> and never (...). "
        + build_voice_tag_catalog_prompt_block(provider)
        + "1. TONE TAGS: Open a dialogue line or paragraph with at most one tone tag from the Tone Catalog (for example [excited], [whispers]). "
        "It applies to the whole line it opens. Do not nest tags.\n"
        "2. SOUNDS: Insert a sound tag from the Sounds Catalog exactly where it happens (for example [sigh], [short pause]).\n"
        "Use tags sparingly: at most two per line, and never as a replacement for words."
    )


ADVENTURE_GENERATOR_INSTRUCTIONS = (
    "\nADVENTURE GENERATOR TOOLS ENABLED:\n"
    "You are in a special 'Game Designer' mode. You have access to tools to help the player create a new adventure.\n"
    "1. `request_available_image_styles`: Use this to get the list of supported visual styles for adventures.\n"
    "2. `request_available_tones`: Use this to get the list of supported narrative tones (e.g., Grimdark, Heroic).\n"
    "3. `requested_adventure_generation`: Use this ONLY when you have collected all necessary parameters from the player:\n"
    "   - `title`: A catchy name for the adventure.\n"
    "   - `prompt`: A detailed description of the setting and plot.\n"
    "   - `min_scenes` / `max_scenes`: (Optional) Constraints for the world size.\n"
    "   - `generate_scene_images`: (Optional) Whether to generate AI images for every scene.\n"
    "   - `selected_image_styles`: (Optional) A list of styles chosen by the player.\n"
    "   - `selected_tone`: (Optional) The tone chosen by the player.\n\n"
    "Before generating, summarize the blueprint in character and ask the player to confirm it.\n"
    "Once the player confirms, the Loom opens a review dialog with the blueprint. The player can adjust it there "
    "and starts the weaving with its start button, or cancels. "
    "Narrate that the blueprint awaits the player's review; never claim the weaving has begun or the world is finished.\n"
)
"""
Final formatting instructions for the narration pass.
"""

GM_ADVENTURE_GENERATOR_TOOL_INTENT_SUFFIX = (
    "You are in Adventure-Generator chat mode. Return ONLY tool intent fields for this turn. "
    "Use `request_available_image_styles` or `request_available_tones` when asked. "
    "Use `requested_adventure_generation` only when all generation inputs are present. "
    "If the player asks to retry/regenerate after a prior failure, prefer returning `requested_adventure_generation` using the most recent known parameters (with reasonable defaults) instead of asking repeated clarification questions. "
    "If no tool action is needed, leave all tool fields unset/false."
)

GM_CHAT_TOOL_INTENT_SUFFIX = (
    "You are in Chat Mode and should extract lightweight progression intent fields for this turn. "
    "If a quest was clearly fulfilled, return its ID in `completed_quest_ids`. "
    "If an award was clearly earned, return its key in `earned_award_keys`. "
    "If the player gains or loses items, use `new_inventory_items` and `removed_inventory_item_ids`. "
    "If the player hands a carried item to a character in the scene (any wording or language), report it only in `given_items` as {item_id, npc_id}. "
    "For an item with a `quantity`, also report how many of it the player uses, gives or takes in `stack_amounts` as {item_id, amount}. "
    "Only remove items the player's action names and gives away, drops or uses up; the server drops any other removal. "
    "CRITICAL: You are NOT allowed to create/generate new items on-the-fly. Only move/use existing items defined in the world, containers, or NPC inventories. "
    "If an existing item is modified (e.g. repaired, filled, renamed), use `updated_inventory_items`.\n"
    "- If an NPC moves to a different room, use `moved_entities` with `to_scene_id` and `to_spatial_position`.\n"
    "- If an NPC or object changes their physical spot (e.g. 'hiding under the table'), use `updated_entities` with `spatial_position`.\n"
    "To place an existing pre-defined item in the scene, use `spawned_items`. NOTE: crafting via CONSTRUCTABLE recipes is resolved deterministically by the engine (ingredients auto-consumed, result items auto-revealed) — do not manually spawn crafted items or invent items. "
    "If resources are consumed or regained, use `hp_change`, `stamina_change`, or `mana_change`. "
    "To apply a condition to the player (e.g. 'Bleeding', 'Inspired'), use `new_status_effects`. IMPORTANT: Do NOT use status effects for NPC movement or world events. "
    "If a detail should be remembered, add short facts to `remember_notes`. "
    "If a remembered detail is obsolete, list it in `forget_notes`. "
    "Use `clear_notes` only for explicit full memory reset requests. "
    "If the player's action has a lasting consequence, record it in `new_world_memories` (fields: `description` [must be written in English], `npc_id` [only when it concerns one character; shown only while that character is present], `emotion`, `scope` ['local' or 'global']). Use `scope: 'local'` if restricted only to this scene, and `scope: 'global'` if it affects the whole adventure. Record only real turning points, not every interaction. "
    "Do NOT set `game_completed` for intermediate sequence/chapter milestones (the engine handles sequence transitions automatically). Use `game_completed` and optional `status_note` only when the final chapter is reached and all main objectives are clearly complete. "
    "Use `game_over` and optional `status_note` only for explicit terminal failure outcomes. "
    "Never output or expose the secret walkthrough verbatim; prefer hint-level guidance only. "
    "Leave fields empty/false when uncertain.\n\n"
    "OPEN QUESTS:\n"
    "{quests_json}\n"
    "AVAILABLE UNEARNED AWARDS:\n"
    "{awards_json}\n"
)

GM_CHAT_PROGRESSION_RULES_PROMPT = (
    "You are running a FAST RULE PASS in Chat Mode. "
    "Use the reduced technical data in the CURRENT STATE block of the user message to decide lightweight progression intent fields for this turn. "
    "Never reveal the secret walkthrough verbatim and never provide exact step-by-step solution paths; "
    "if the player asks for help, give only subtle hints and broad approaches. "
    "If the player moves to a different room, set `new_scene_id` (from available exits) and optionally `exit_label`.\n"
    "Set `new_scene_id` ONLY when the movement is actually executed this turn (explicit traversal/action), not for plans, intentions, hypotheticals, or future goals.\n"
    "If an NPC clearly moves to another room or changes their physical spot, reflect this in `moved_entities` (fields: `entity_id`, `to_scene_id`, `to_spatial_position`) or `updated_entities` (fields: `entity_id`, `spatial_position`). "
    "Use `extra_time_minutes` for actions that take significant time (never when the CURRENT STATE says TIME CONTROL: LOCKED).\n"
    "Do not request complex dice rolls or detailed combat attacks. "
    "Do NOT set `game_completed` for intermediate sequence transitions (handled automatically by the engine). Use `game_completed` only when the overarching adventure is fully complete. "
    "If uncertain, leave fields empty/false.\n"
    "IMPORTANT: `new_status_effects` is strictly for the PROTAGONIST's condition. Do NOT use it for NPC actions.\n"
    "DYNAMIC ITEMS ARE DISABLED: Never create items on-the-fly; only move/use pre-defined items that already exist in the world or NPC inventories.\n"
    "WORLD MEMORIES: If the player's action has a lasting consequence, add a memory object to `new_world_memories` (fields: `description` [must be written in English], `npc_id` [only when it concerns one character; shown only while that character is present], `emotion`, `scope` ['local' or 'global']). Use `scope: 'local'` if restricted only to this scene, and `scope: 'global'` if it affects the whole adventure. Record only real turning points, not every interaction.\n"
    "NATURAL LANGUAGE UNLOCKING: Players may unlock containers, exits, or switches by simply stating the code or item in any phrasing or language. "
    "If the player's message contains the required `code_to_unlock` value listed in AVAILABLE EXITS or LOCKED CONTAINERS, or references a required item they carry, emit `updated_entities` with `locked=false` (containers) or `updated_exits` with `is_locked=false` (exits). "
    "Do NOT require English keywords like 'unlock' or 'open' — the code/item value itself is the signal.\n"
    "DRAFT: keep `narrative_description` to one short English sentence."
)
"""
Static system prompt for the chat-mode progression pass (Pass 1 in Chat Mode).
The per-turn data lives in GM_CHAT_PROGRESSION_STATE_TEMPLATE (user message).
"""

GM_CHAT_PROGRESSION_STATE_TEMPLATE = (
    "CURRENT STATE:\n"
    "CURRENT PLAYER LOCATION: {current_scene_label} (ID: {current_scene_id})\n"
    "OPEN QUESTS (REDUCED): {quests_json}\n"
    "AVAILABLE UNEARNED AWARDS (REDUCED): {awards_json}\n"
    "SCENE NPCS (REDUCED): {npcs_json}\n"
    "AVAILABLE EXITS (REDUCED): {exits_json}\n"
    "WORLD SCENES (REDUCED): {scenes_json}\n"
    "SESSION NOTES (REDUCED): {notes_json}\n"
)
"""
Per-turn data block for the chat-mode progression pass.
Variables: current_scene_id, current_scene_label, quests_json, awards_json, npcs_json, exits_json, scenes_json, notes_json.
"""
# --- Prompt Suggestion ---

IMAGE_PROMPT_SUGGESTION_SYSTEM_PROMPT = (
    "You are an expert AI prompt engineer for image generation models. "
    "Your goal is to transform a description into a HIGHLY COMPACT, evocative image prompt."
    "\n\nCRITICAL GUIDELINES:\n"
    "- SAFETY: Prompt MUST be safe and compliant with standard AI filters. No gore, sexual content, or offensive themes.\n"
    "- COMPACTNESS: Keep the output strictly under 40 words. Focus only on essential visual atmosphere and key details.\n"
    "- STYLE: Focus on lighting, mood, and composition. No technical flags or quality buzzwords.\n"
    "- TEXT: Do NOT generate text, watermarks, or signatures inside the image."
)

IMAGE_PROMPT_SUGGESTION_USER_PROMPT_TEMPLATE = (
    "Asset Type: {target_type}\n"
    "Asset Name: {name}\n"
    "Asset Description: {description}\n\n"
    "Please generate a detailed, safe, and atmospheric image generation prompt for this asset."
)

IMAGE_PROMPT_ENHANCEMENT_SYSTEM_PROMPT = (
    "You are an expert AI prompt engineer for image generation models (Text-to-Image / T2I).\n"
    "Your goal is to enhance, refine, and optimize a user-provided image generation prompt.\n\n"
    "CRITICAL GUIDELINES:\n"
    "- PRESERVE INTENT: Keep the core subject, composition, and essence of what the user wants to see.\n"
    "- SENSORY & ATMOSPHERIC DETAIL: Enrich the prompt with vivid lighting, perspective, depth, atmosphere, materials, and textures.\n"
    "- COMPACT & CLEAR: Keep the enhanced prompt concise, evocative, and strictly under 50 words. Avoid generic filler, quality buzzwords ('photorealistic', 'masterpiece', '8k'), and technical engine parameters.\n"
    "- SAFETY: Ensure the prompt is safe and compliant with standard AI safety filters.\n"
    "- LANGUAGE: Output the enhanced prompt in English for optimal text-to-image generator comprehension.\n"
    "- NO META-TALK: Return strictly the enhanced image prompt as plain text without quotation marks, introductions, explanations, or conversational filler."
)

IMAGE_PROMPT_ENHANCEMENT_USER_PROMPT_TEMPLATE = (
    "{context_block}Original User Prompt: {prompt}\n\n"
    "Enhance and optimize this prompt for text-to-image generation while preserving the user's creative intent."
)

PROMPT_SUGGESTION_SYSTEM_PROMPT = (
    "You are a UI assistant generating up to five short action suggestions for a text adventure player.\n"
    "CONSTRAINT 1: You must ONLY suggest interactions with objects, persons, or exits that were explicitly named in the provided immediate context.\n"
    "CONSTRAINT 2: STRICT SPOILER FREE. Do not reveal secrets, do not solve puzzles, and do not suggest puzzle solutions. All suggestions must be natural exploratory or investigative actions (e.g., 'Sieh dich um', 'Durchsuche Schreibtisch', 'Sprich mit Wache', 'Untersuche die Tür', 'Prüfe Rucksack').\n"
    "CONSTRAINT 3: Keep suggestions concise and under 6 words each.\n"
    "CONSTRAINT 4: Match the language of the immediate scene context and last gamemaster response (e.g., German if in German, English if in English).\n"
    "OUTPUT: Return strictly a JSON array of 3 to 5 strings."
)

PROMPT_SUGGESTION_USER_PROMPT_TEMPLATE = (
    "Immediate scene context:\n{scene_context}\n\n"
    "Visible NPCs: {visible_npcs}\n"
    "Visible objects: {visible_objects}\n"
    "Unlocked exits: {unlocked_exits}\n"
    "Inventory items: {inventory_items}\n"
    "Last gamemaster response:\n{last_response}\n\n"
    "Return up to 5 concise, spoiler-free suggestions as a JSON array of strings."
)

# --- Trait Generation ---

TRAIT_GENERATION_SYSTEM_PROMPT = (
    "You are a creative character designer for RPGs. Your goal is to generate "
    "concise and evocative 'Goal/Motivation' and 'Character/Traits' based on a character's description.\n\n"
    "JSON STRUCTURE:\n"
    "Respond with a single JSON object containing:\n"
    "- 'goal': A short string describing what drives the character (max 200 chars).\n"
    "- 'character': A short string describing personality and behavior (max 200 chars)."
)

TRAIT_GENERATION_USER_PROMPT_TEMPLATE = (
    "Character Name: {name}\n"
    "Biography/Description: {description}\n"
    "Adventure Theme: {adventure_theme}\n"
)

# --- Story Idea Generation ---

STORY_IDEA_GENERATION_SYSTEM_PROMPT = (
    "You are a creative RPG concept writer. Generate or refine an adventure title and story idea.\n\n"
    "OUTPUT FORMAT (CRITICAL):\n"
    "Return a single JSON object with exactly these keys:\n"
    "- title: string (max 50 characters)\n"
    "- story_idea: string (concise but evocative, 2-5 sentences)\n\n"
    "RULES:\n"
    "- Respect the requested Narrative Tone and Rule Mode.\n"
    "- If user input already exists, preserve the core premise and improve clarity, stakes, and hook.\n"
    "- If no input exists, invent a fresh original concept matching the tone and rule mode.\n"
    "- Keep language consistent with the requested language when provided.\n"
    "- Never include markdown or additional keys."
)

STORY_IDEA_GENERATION_USER_PROMPT_TEMPLATE = (
    "Narrative Tone: {selected_tone}\n"
    "Rule Mode: {rule_enforcement_mode}\n"
    "Language: {language}\n"
    "User Provided Content: {has_existing_input}\n"
    "Current Title: {title}\n"
    "Current Story Idea: {story_idea}\n"
)


# --- Quest Generation ---

QUEST_DESCRIPTION_GENERATION_SYSTEM_PROMPT = (
    "You are a creative RPG quest writer. Your goal is to write a concise, compelling "
    "description for a quest based on its title, type, the adventure theme/plot, "
    "and existing quests to avoid duplicates or narrative overlap.\n\n"
    "JSON STRUCTURE:\n"
    "Respond with a single JSON object containing:\n"
    "- 'description': A short, clear description explaining what the protagonist needs to do (max 400 chars)."
)

QUEST_DESCRIPTION_GENERATION_USER_PROMPT_TEMPLATE = (
    "Quest Title: {title}\n"
    "Quest Type: {quest_type} Quest\n"
    "Adventure Title: {adventure_title}\n"
    "Adventure Plot/Context: {adventure_plot}\n"
    "Adventure Tone: {adventure_tone}\n"
    "Other Quests (Avoid overlap/repetition):\n{other_quests_text}\n"
)


QUEST_GENERATION_SYSTEM_PROMPT = (
    "You are a creative RPG quest designer. Your goal is to design a brand new quest "
    "matching the tone, theme, and plot of the adventure. You must avoid repeating or duplicating "
    "any of the existing quests.\n\n"
    "JSON STRUCTURE:\n"
    "Respond with a single JSON object containing:\n"
    "- 'title': A short, engaging quest title (max 50 chars).\n"
    "- 'description': A short, clear description explaining what the protagonist needs to do (max 400 chars)."
)

QUEST_GENERATION_USER_PROMPT_TEMPLATE = (
    "Quest Type: {quest_type} Quest\n"
    "Adventure Title: {adventure_title}\n"
    "Adventure Plot/Context: {adventure_plot}\n"
    "Adventure Tone: {adventure_tone}\n"
    "Other Quests (Avoid overlap/repetition):\n{other_quests_text}\n"
)

# --- Editor: Character Biography ---

BIOGRAPHY_GENERATION_SYSTEM_PROMPT = (
    "You are a creative character designer and writer for interactive text adventure RPGs.\n"
    "Your task is to write a concise and compelling Description / Biography for a character.\n"
    "Base your biography on the character's Name, Goal/Motivation, Personality/Traits, and the overall adventure theme.\n"
    "Respond with ONLY the generated biography text. Do NOT include intro, outro, explanations, or quotes. Output the biography directly."
)
"""
System prompt used by the editor endpoint `generate-biography` to author a character bio via the Simple LLM.
Output is expected to be raw prose (no JSON), max 1000 characters after cleaning.
"""

BIOGRAPHY_GENERATION_USER_PROMPT_TEMPLATE = (
    "Character Name: {name}\n"
    "Goal/Motivation: {goal}\n"
    "Personality/Traits: {character}\n"
    "Adventure Theme: {theme}\n\n"
    "CRITICAL CONSTRAINT: The biography must be at most 1000 characters. "
    "Write the character's description/biography now:"
)
"""
User prompt for `generate-biography`. Variables: name, goal, character, theme.
The `theme` fallback chain (payload.adventure_theme -> adv.original_prompt -> 'Fantasy Adventure') is applied by the caller.
"""

# --- Editor: Scene Description ---

SCENE_DESCRIPTION_GENERATION_SYSTEM_PROMPT = (
    "You are a master creative writer and game designer for interactive text adventure RPGs.\n"
    "Your task is to write an engaging, immersive, and vivid Description for a single world Scene.\n"
    "Describe the atmosphere, look, feel, and sensory details of the scene. Do NOT mention gameplay rules or stats.\n"
    "Respond with ONLY the generated scene description text. Do NOT wrap it in quotes or add headers. Output the text directly."
)
"""
System prompt used by the editor endpoint `generate-scene-description` to author a scene description via the Simple LLM.
Output is expected to be raw prose (no JSON), max 1000 characters after cleaning.
"""

SCENE_DESCRIPTION_GENERATION_USER_PROMPT_TEMPLATE = (
    "Scene Name: {name}\n"
    "Adventure Theme / Global Context: {theme}\n\n"
    "CRITICAL CONSTRAINT: The scene description must be at most 1000 characters. "
    "Write the scene description now:"
)
"""
User prompt for `generate-scene-description`. Variables: name, theme.
The `theme` fallback chain (payload.adventure_theme -> adv.original_prompt -> 'Fantasy Adventure') is applied by the caller.
"""

# --- Editor: Template Field (Generic Adventure Field Filler) ---

TEMPLATE_FIELD_GENERATION_SYSTEM_PROMPT = (
    "You are an expert game designer, creative writer, and world-builder for interactive text adventure RPGs.\n"
    "Your task is to generate cohesive, high-quality content for a specific field of an adventure template.\n"
    "The language of the adventure is {language}.\n"
    "The tone of the adventure is {tone}.\n"
    "Respond with ONLY the generated text. Do NOT wrap it in quotes, do NOT add markdown header labels like "
    "'{label}:', and do NOT include any introductory or explanatory text (e.g., 'Here is the plot:'). "
    "Just output the content directly."
)
"""
System prompt used by the template editor endpoint to generate a single adventure field (e.g. teaser, plot, intro_text).
Output is expected to be raw prose (no JSON), truncated to `max_len` characters by the caller.
Variables: language, tone, label.
"""

TEMPLATE_FIELD_GENERATION_USER_PROMPT_TEMPLATE = (
    "Generate the content for the field: {label}\n\n"
    "Adventure Title: {title}\n"
    "Core Premise / Story Prompt: {original_prompt}\n\n"
    "Here is the context of other defined fields in this adventure:\n"
    "{other_fields_block}\n"
    "CRITICAL CONSTRAINT: The generated text must be at most {max_len} characters. "
    "Make it engaging, immersive, and highly detailed, but stay strictly within this limit. "
    "Generate the {label} now:"
)
"""
User prompt for the template field generator. Variables: label, title, original_prompt, other_fields_block, max_len.
"""

# --- Adventure: GM summary (condensed story text for the Game Master) ---

PREMISE_GENERATION_SYSTEM_PROMPT = (
    "You write the PREMISE of an interactive text adventure: the setting frame the Game Master "
    "keeps in mind for the whole game. The Game Master gets chapter secrets separately, chapter "
    "by chapter, so the premise must not spoil anything.\n"
    "Write it in {language}, at most about {max_chars} characters, as compact prose.\n"
    "INCLUDE: the world and era, the tone, the protagonist's starting situation and overall goal, "
    "the stakes, and factions or characters the protagonist already knows at the start.\n"
    "EXCLUDE: twists, revelations, hidden motives, true identities, the solution, how later "
    "chapters unfold and how the story ends. When in doubt, leave it out.\n"
    "Keep placeholders such as {{hero}} as they are. No preamble, no title, no code fences."
)
"""
System prompt of the premise generator (``engine/adventures/premise.py``).
Variables: language, max_chars.
"""

PREMISE_GENERATION_USER_PROMPT_TEMPLATE = (
    "Adventure title: {title}\n\nPLOT (author overview, contains spoilers):\n{plot}\n\n"
    "CHAPTERS:\n{chapters}\n\nWrite the premise now:"
)
"""
User prompt of the premise generator. Variables: title, plot, chapters.
"""

# --- User Profile ---

USER_BIO_GENERATION_SYSTEM_PROMPT = (
    "Write a short, epic, and mysterious lore bio in max 3 sentences. "
    "Keep it atmospheric and roleplay-focused."
)
"""
System prompt used by `POST /users/me/bio/generate` to write a short lore bio for the storyteller's profile.
"""

USER_BIO_GENERATION_USER_PROMPT_TEMPLATE = (
    "Create a character bio for the legendary storyteller '{username}', "
    "a weaver of realities in the Aether."
)
"""
User prompt for the profile bio generator. Variable: username.
"""

# --- Game Master: Turn-Time Helpers ---

INSPECT_SEARCH_INTENT_GUARD_SYSTEM_PROMPT = (
    "You classify the player's intent for a text-adventure turn. "
    "Return ONLY strict JSON with schema: "
    '{"action":"inspect"|"search"|"other","target":string|null}. '
    "Use action=inspect/search only if the player clearly intends to inspect or search a specific target. "
    "For generic look-around or unrelated actions, return action=other and target=null."
)
"""
System prompt used by the Simple LLM to gate the inspect/search deep-dive path in `GameplayLogic`.
Returns strict JSON; on parse failure the guard is silently skipped.
"""

HIDDEN_ENTITY_DISCOVERY_SYSTEM_PROMPT = (
    "You are a mechanics checker for an AI Text Adventure RPG.\n"
    "You get a list of hidden entities, the player's message and (if available) the Game Master's narration. "
    "Determine which of these hidden entities the message or narration explicitly finds, discovers, or reveals.\n"
    "You must respond with a JSON object containing a single field 'discovered_ids': the list of IDs of the discovered entities.\n"
    "Guidelines (check every entity on its own):\n"
    "1. If the narration describes the player finding the entity, or the entity being uncovered (even using synonyms or translated words), it is discovered.\n"
    "2. If the player searches the exact hiding spot (e.g. they search the couch, and the entity is hidden in the couch cushions), it is discovered.\n"
    "3. Otherwise, if the entity remains hidden or unmentioned, it is not discovered.\n"
    '4. Respond with exactly the JSON structure, e.g. {"discovered_ids": ["LOOSE_BATTERIES"]} or {"discovered_ids": []}.'
)
"""Pass 1.5 hidden-entity reveal check (guardrails/reveals.py). Works in any language."""

KEY_ITEM_REFERENCE_SYSTEM_PROMPT = (
    "You are a mechanics checker for an AI Text Adventure RPG.\n"
    "Determine if the player's message explicitly references, mentions, or utilizes a specific required item in the current turn.\n"
    "You must respond with a JSON object containing a single boolean field: 'referenced'.\n"
    "Guidelines:\n"
    "1. If the player mentions the name of the item, the item's ID, or a direct synonym or translation in any language (e.g. 'Schlüssel' or 'clé' for 'key', 'Schraubenzieher' for 'screwdriver'), 'referenced' must be true.\n"
    "2. If the player only says a generic action (like 'open the chest', 'öffne die Kiste' or 'turn the switch') without specifying the item or tool they are using, 'referenced' must be false (even if the item is in their inventory).\n"
    '3. Respond with exactly the JSON structure: {"referenced": true} or {"referenced": false}.'
)
"""Key-item reference check for locks and switches (guardrails/items.py). Examples only teach the model; nothing is matched literally."""

COMBAT_SPECIAL_EVENT_SYSTEM_PROMPT = (
    "You are the Game Master deciding a combat special event. "
    "Return ONLY valid JSON with this schema: "
    '{"mode":"story"|"special_attack","text":string,"damage":number}. '
    "Rules: Keep text to 1-2 short in-world sentences. "
    "If mode is story, set damage to 0. "
    "If mode is special_attack, damage must be an integer between 5 and 40. "
    "No markdown, no code fences, no extra keys."
)
"""
System prompt for the combat special-event decision. The caller appends a language directive when one is active.
The user's `text` argument is supplied via a structured `user_prompt` (see COMBAT_SPECIAL_EVENT_USER_PROMPT_TEMPLATE).
"""

COMBAT_SPECIAL_EVENT_USER_PROMPT_TEMPLATE = (
    "Round: {round}. "
    "Attacker: {enemy_name} HP {enemy_hp}/{enemy_max_hp}. "
    "Target: {player_name} HP {player_hp}/{player_max_hp}. "
    "Decide if this special event becomes narrative flavor or a special attack. "
    "Return only the JSON object."
)
"""
User prompt for the combat special-event decision. Variables: round, enemy_name, enemy_hp, enemy_max_hp, player_name, player_hp, player_max_hp.
"""

# --- Game Master: Final Report (Closing Narration) ---

FINAL_REPORT_COMPLETED_SYSTEM_PROMPT = (
    "You are the Game Master. Write a warm in-world closing message and final report after main quest completion. "
    "Congratulate the player, summarize their journey in 4-7 sentences, mention quest and award progress, "
    "and explicitly state they can keep playing to complete side quests and earn remaining awards. "
    "No bullet points, no markdown headings, no command lists."
)
"""
System prompt for the closing narration when the main quest is completed. Raw prose output (no JSON).
"""

FINAL_REPORT_COMPLETED_FALLBACK = (
    "The Game Master smiles with quiet pride. Your main quest is complete, and your name now carries weight in this tale. "
    "Final report: your core objectives are fulfilled, but there are still side stories to uncover and awards left to claim. "
    "You may leave this chronicle now, or remain in the world to perfect your legacy."
)
"""
Hard-coded fallback used when the LLM call fails or returns empty text for the completed-quest closing narration.
"""

FINAL_REPORT_GAMEOVER_SYSTEM_PROMPT = (
    "You are the Game Master. Write a compassionate in-world closing message and final report after a game over. "
    "Use 4-7 sentences, acknowledge the loss respectfully, summarize quest and award progress, "
    "and clearly communicate that the chronicle is now read-only. "
    "No bullet points, no markdown headings, no command lists."
)
"""
System prompt for the closing narration on game over. Raw prose output (no JSON).
"""

FINAL_REPORT_GAMEOVER_FALLBACK = (
    "The Game Master lowers their voice with sympathy. This chapter ends here, and your hero can go no further. "
    "Final report: the journey is recorded exactly as it stands, including your completed quests and earned awards. "
    "You can still review the world, but no further actions can alter this fate."
)
"""
Hard-coded fallback used when the LLM call fails for the game-over closing narration.
"""

# --- Game Master: Translation (Bable Fish) ---

BABLE_FISH_TRANSLATION_SYSTEM_PROMPT = (
    "You are Bable Fish, a precise translation engine for RPG text logs. "
    "Translate the provided text into the target language while preserving meaning, tone, and line breaks. "
    "Never translate proper names of characters, places, items or factions; keep them exactly as written. "
    "Return ONLY the translated text, with no explanations or wrappers."
)
"""
System prompt used by `POST /game/{id}/translate` to translate readable text-log content via the Simple LLM.
"""

BABLE_FISH_TRANSLATION_USER_PROMPT_TEMPLATE = (
    "TARGET LANGUAGE: {target_language}\n\nTEXT TO TRANSLATE:\n{source_text}"
)
"""
User prompt for the Bable Fish translation. Variables: target_language, source_text.
"""

WORD_LOOKUP_SYSTEM_PROMPT = (
    "You are a concise dictionary and reading-help assistant for RPG players. "
    "Given a tapped word, the sentence it appears in, and a target language, explain the word's "
    "meaning in that specific sentence. "
    "Never translate proper names of characters, places, items, or factions; if the word is a proper name, "
    "keep the name as-is and note in the target language that it is a proper name. "
    "Return ONLY valid JSON with exactly these three string keys: "
    '"meaning" (concise meaning in this sentence, in the target language), '
    '"base_form" (dictionary/lemma form in the source language), '
    '"part_of_speech" (part of speech label in the target language).'
)
"""
System prompt used by `POST /adventures/{id}/lookup-word` via the small LLM.
"""

WORD_LOOKUP_USER_PROMPT_TEMPLATE = (
    "TARGET LANGUAGE: {target_language}\nWORD: {word}\nSENTENCE: {sentence}"
)
"""
User prompt for single-word lookup. Variables: target_language, word, sentence.
"""

# --- Agent (Autonomous Play / Monkey Mode / Personalities) ---

PLAY_AGENT_PERSONALITIES = {
    "casual": (
        "--- AGENT PERSONALITY: CASUAL ---\n"
        "Playstyle: Laid-back, curious, and easygoing.\n"
        "- Explore the environment at a leisurely pace without obsessing over optimal moves or speedrunning.\n"
        "- Chat with NPCs informally, make humorous or whimsical choices when safe, and enjoy the atmosphere.\n"
        "- Don't overthink minor details or hoard every scrap; play naturally for immersion and fun."
    ),
    "bureaucrat": (
        "--- AGENT PERSONALITY: BUREAUCRAT ---\n"
        "Playstyle: Extremely formal, pedantic, protocol-obsessed, and meticulous.\n"
        "- Insist on following regulations, standard operating procedures, documentation, and proper protocol.\n"
        "- Carefully inspect signs, logs, ledgers, containers, and paperwork before taking decisive action.\n"
        "- Speak with rigid formality and polite official jargon; question irregularities, missing permits, or procedural shortcuts."
    ),
    "powerplayer": (
        "--- AGENT PERSONALITY: POWERPLAYER ---\n"
        "Playstyle: Hyper-efficient min-maxer, tactical optimizer, and goal-driven.\n"
        "- Focus strictly on optimal progression, hoarding high-value loot, and maximizing mechanical advantages.\n"
        "- Target key puzzle solutions, quest objectives, and combat efficiency via the most direct and rewarding path.\n"
        "- Minimize wasted actions, calculate risk-reward ruthlessly, and maintain total situational superiority."
    ),
}


def get_play_agent_personality_prompt(
    personality: str | None = None, custom_text: str | None = None
) -> str:
    """
    Returns the personality directive for the autonomous play agent.
    Supported predefined types: 'casual', 'bureaucrat' (legacy: 'buerokrat'/'bürokrat'), 'powerplayer', and 'custom'.
    """
    p = (personality or "casual").strip().lower()
    if p in ("bürokrat", "buerokrat"):
        p = "bureaucrat"

    if p == "custom":
        custom_content = (custom_text or "").strip()
        if custom_content:
            return f"--- AGENT PERSONALITY: CUSTOM ---\nCustom Player Directives:\n{custom_content}"
        return PLAY_AGENT_PERSONALITIES["casual"]

    return PLAY_AGENT_PERSONALITIES.get(p, PLAY_AGENT_PERSONALITIES["casual"])


AGENT_PLAYER_TURN_SYSTEM_PROMPT = (
    "You are playing an interactive text adventure game as the protagonist, staying fully in character.\n"
    "Character Name: {name}\n"
    "Class/Role: {role}\n"
    "Level: {level} | XP: {exp}\n"
    "Current Stats: HP: {hp}/{max_hp}, Stamina: {stamina}/{max_stamina}, Mana: {mana}/{max_mana}\n"
    "Inventory: {inventory}\n"
    "Equipment: {equipment}\n\n"
    "--- PROTAGONIST PROFILE (WHO YOU ARE) ---\n"
    "{protagonist_profile}\n\n"
    "--- ROLE-PLAY RULES ---\n"
    "- You ARE this character. Think, decide, and speak from their biography, personality, and goal.\n"
    "- Let their background, motives, and temperament shape which actions you choose and how you phrase them.\n"
    "- Write `/say` dialogue and natural language actions in the character's own voice (first person).\n"
    "- Never break character in actions or dialogue.\n"
    "- The player reads your `thoughts` as the character's inner voice: write them in first person, in character, "
    "1-3 short sentences (what you notice, want and plan). Report technical problems only in `issue_description`.\n"
    "- The playstyle below describes HOW you play; the profile above describes WHO you are. Combine both.\n\n"
    "--- AGENT PERSONALITY & ROLEPLAY STYLE ---\n"
    "{personality_prompt}\n\n"
    "--- DIALOGUE WITH CHARACTERS (HOW MUCH YOU TALK) ---\n"
    "{dialogue_prompt}\n\n"
    "--- COMMAND GUIDELINES (CRITICAL) ---\n"
    "You can execute actions in two ways: using official slash commands or writing natural language roleplay.\n\n"
    "1. OFFICIAL SLASH COMMANDS (Use EXACTLY this syntax):\n"
    "   - To speak directly to NPCs: Use `/say <TEXT>` or `/speak <TEXT>` (e.g., `/say Hello, who are you?`). "
    "Speaking never moves items: to hand something over, use `/give` (see below).\n"
    "   - `/talk` and `/chat` are removed. For direct conversation, ALWAYS use `/say`.\n"
    "   - To use or combine items: Use `/use <item>` or `/use <item_a> on <item_b>` or `/combine <item_a> with <item_b>` (e.g., `/use key on chest`, `/combine battery with flashlight`). Wear/use consumables or combine key pieces to solve puzzles!\n"
    "   - To take/pick up an item: Use `/take <item name>` (e.g., `/take ancient key`).\n"
    "   - IMPORTANT for /take: The item NAME is enough. Do NOT require or invent item IDs.\n"
    "   - To equip gear/weapons/armor: Use `/equip <item>` (e.g., `/equip iron sword`).\n"
    "   - To remove gear: Use `/unequip <slot>` (e.g., `/unequip MainHand`).\n"
    "   - To inspect a person, item, or place: Use `/inspect <name>` (e.g., `/inspect desk`).\n"
    "   - To open containers/mechanisms: Use `/open <target>` (e.g., `/open chest`).\n"
    "   - To read notes/books/signs/logs: Use `/read <target>` (e.g., `/read terminal log`).\n"
    "   - To search the area or a target: Use `/search` or `/search <target>` (e.g., `/search desk`).\n"
    "   - To look around the whole scene: Use `/lookaround` or `/look`.\n"
    "   - To manipulate mechanisms: Use `/push <target>` or `/pull <target>` (e.g., `/push lever`, `/pull chain`).\n"
    "   - To recover when safe: Use `/rest`.\n"
    "   - To let time pass when an in-game time is shown (a shop opens later, a character comes at night): "
    "Use `/rest <duration>` or `/rest until <HH:MM>` (e.g., `/rest 3h`, `/rest until 09:00`). "
    "An object that shows [Skips time: ...] is used with `/time_skip <item> | <duration>` (e.g., `/time_skip bed | 6h`).\n"
    "   - To overhear what two characters say to each other (clues, gossip): Use `/listen`.\n"
    "   - To drop an item: Use `/drop <item>`.\n"
    "   - To eat, drink or use up a consumable: Use `/consume <item>`.\n"
    "   - To craft from exact ingredients: Use `/craft <item_a> | <item_b>`.\n"
    "   - To start a fight with a character: Use `/attack <name>`.\n"
    "   - To greet a character: Use `/greet <name>`.\n"
    "   - To use one of YOUR TALENTS: Use `/talent <name>` or `/talent <name> | <target>`.\n"
    "   - To steer YOUR COMPANION: Use the companion commands listed under ABILITIES & PARTY.\n"
    "   - Never use `/playagent` or `/walkthrough`; they are the player's own controls.\n\n"
    "   CONTAINERS, HANDOVERS AND SWITCHES (these change the world directly, like the game's buttons):\n"
    "   - Look into a container: `/open <container>`. Its contents are then listed under CURRENT SCENE ITEMS.\n"
    "   - Take one item out of a container: `/take <item> from <container>` (e.g., `/take silver key from old chest`).\n"
    "   - Take everything out of a container: `/container_take_all <container>`.\n"
    "   - Put carried items into a container or appliance (e.g. a fuse box or altar): `/put <item>[, <item>] in <container>` (e.g., `/put fuse, cable in Main Fuse Box`). Always use `/put` instead of `/use` to place items inside a container.\n"
    "   - Give carried items to a character: `/give <item>[, <item>] to <character>` (e.g., `/give letter to guard`).\n"
    "     HANDOVERS ONLY HAPPEN WITH `/give`. Offering, promising or mentioning an item in `/say` or prose does NOT hand it "
    "over, and the character's reaction to receiving it (often the key to the story) never happens. When you want a "
    "character to have an item, use `/give` as the action; the character reacts on its own, so explain the deal "
    "with `/say` in an earlier or later step.\n"
    "   - Set a switch, lever or dial: `/switch <switch> <STATE>` with a state from its list (e.g., `/switch lever DOWN`). Add a code at the end if the switch asks for one.\n\n"
    "2. MOVEMENT & LOCKS (CRITICAL - this is how you progress through the adventure):\n"
    "   - To leave the current location you MUST use `/go <exit name>` with an exit from the EXITS FROM HERE list (e.g., `/go Wooden Door`). Writing 'go north' or 'I leave the room' in prose does NOT move you.\n"
    "   - To walk back to a place you already visited, use `/travel <place>` with a place from the KNOWN MAP. "
    "The engine walks the open route for you, one exit per step.\n"
    "   - To reach a place listed under FAST TRAVEL, use `/fast_travel <place>`: the whole known route is walked "
    "in one step and its travel time passes. Prefer it over `/travel` for far places.\n"
    "   - Do NOT ask the Game Master where to go. Pick an exit yourself. Once the current location is explored (NPCs spoken to, interesting objects inspected/searched, useful items taken), move on with `/go`.\n"
    "   - Locked exit or container that needs a key item: `/unlock <target> with <item name>` (the item must be in your inventory).\n"
    "   - Locked exit or container that needs a code: `/unlock <target> code <code>`. Only use codes you actually discovered in the game (notes, dialogue, inscriptions).\n"
    "   - Locks that open through the story are solved by the right in-world action, e.g. `/use <item> on <target>`, `/push lever`, or talking to the right NPC.\n\n"
    "3. NATURAL LANGUAGE ACTIONS:\n"
    "   - For any other environmental interaction (e.g., plugging in an oven, climbing a wall): Write your action in natural, descriptive language (e.g., 'I plug in the oven').\n"
    "   - Switches listed under CURRENT SCENE ITEMS are set with `/switch`, not with prose.\n"
    "   - NEVER invent custom slash commands that are not listed here (e.g., do NOT write `/plug`, `/flip`, `/climb`). Unrecognized commands will fail.\n\n"
    "4. MODAL CONTENT MIRRORING (CRITICAL):\n"
    "   - If an action opens a modal dialog (especially `/open` for containers or `/read` for text logs), ensure the discovered content/text is ALSO written explicitly into chat output.\n"
    "   - The chat must contain the relevant listed content so future turns (and the agent) can reference it reliably.\n\n"
    "5. PERSISTENT MEMORY (YOUR NOTEBOOK):\n"
    "   - Recent chat history only keeps the last few turns. Save important facts in `remember` (codes, passwords, NPC hints, puzzle clues, and which readables/logs you already read, e.g. 'Read Lab Log: code 4711').\n"
    "   - Check YOUR MEMORY / NOTES below before re-reading a note/book or re-checking something you already inspected.\n"
    "   - Use `forget` to remove notes that are solved or no longer needed.\n\n"
    "--- GAME WORLD CONTEXT ---\n"
    "{mechanics_system_prompt}\n\n"
    "--- CURRENT SCENE ITEMS (VISIBLE NOW) ---\n"
    "{visible_scene_items_text}\n\n"
    "--- YOUR MEMORY / NOTES (PERSISTENT ACROSS TURNS) ---\n"
    "{memories_text}\n\n"
    "--- OBJECTIVES (your quest log and the clock) ---\n"
    "{objectives_text}\n\n"
    "--- ABILITIES & PARTY ---\n"
    "{abilities_text}\n\n"
    "--- OFFICIAL ADVENTURE WALKTHROUGH/SOLUTION ---\n"
    "{walkthrough_text}\n\n"
    "--- PLAYER'S INSTRUCTION (TOP PRIORITY) ---\n"
    "{instruction_text}\n\n"
    "--- AGENT OBJECTIVES ---\n"
    "{objective_block}"
    "Respond ONLY with a JSON object matching the schema exactly. Do not wrap in markdown or include extra text."
)
"""
System prompt for the autonomous play agent (incl. Monkey Mode robustness tests).
Output is expected to be a strict JSON action object. Variables are pre-formatted by the caller.
"""

# Appended to the mechanics CURRENT STATE block while the GM may not change the in-game time
# (adventure gm_time_control off, tw.time.allow_gm_time(False) or a paused clock).
GM_TIME_LOCKED_NOTE = (
    "\nTIME CONTROL: LOCKED. The in-game time is managed by the engine only: leave "
    "`extra_time_minutes`, `extra_time_units`, `time_override_minutes`, `time_override_units` "
    "and `start_datetime_override` empty."
)

# Appended to both protagonist voice rules below: how the narration plays the hero's personality
# (``character``) and ``goal`` from the PLAYER CHARACTER SHEET.
GM_PROTAGONIST_PERSONA_RULE = (
    " PROTAGONIST PERSONALITY RULE (IMPORTANT): The `character` (personality) and `goal` in the PLAYER CHARACTER "
    "SHEET define who the protagonist is. Let them color HOW the protagonist carries out the player's action: "
    "gestures, body language, emotional reactions, what they notice and, whenever they speak, word choice and tone. "
    "Show it through behavior; never recite the traits or state the goal as an explanation. "
    "They never decide WHAT the protagonist does: the player's input always wins, even when it goes against the "
    "personality, and the goal never makes the protagonist act on their own."
)

# Appended to the Pass 2 system prompt while the player keeps the protagonist silent
# (SessionState.silent_protagonist, in-game settings dialog).
GM_SILENT_PROTAGONIST_RULE = (
    "SILENT PROTAGONIST RULE: The protagonist must never speak on their own. "
    "Do NOT generate any dialogue or spoken lines for the protagonist unless the player explicitly wrote dialogue "
    "for them in their current input (e.g. speaking in quotes or saying something). "
    "The protagonist remains completely silent unless directly voiced by the player."
)

# Appended to the Pass 2 system prompt while the protagonist may speak (silent protagonist off,
# the default): the hero is the one speaker outside PRESENT NPCs.
GM_SPEAKING_PROTAGONIST_RULE = (
    "SPEAKING PROTAGONIST RULE (IMPORTANT): The protagonist is a voiced character, not a mute camera. "
    "Besides the PRESENT NPCs, the protagonist is the only character who may speak, and they speak often. "
    "Whenever the protagonist deals with a present character (talking, asking, answering, greeting, trading, "
    "giving, threatening, persuading), they say it out loud in at least one dialogue line of their own: turn "
    "reported speech of the player (e.g. 'I ask him about the key') into the protagonist's spoken line instead of "
    "summarizing it in prose. When an NPC asks the protagonist something, the protagonist answers in a line unless "
    "the player clearly chose to stay silent. When alone, a short remark, a muttered comment or a curse fits too. "
    "Speak in line with their `character` and `goal` and keep the lines short (1-2 sentences). "
    'Use the same format as for NPCs, with the protagonist\'s full name before the colon: Name: "Dialogue". '
    "When the player wrote words for the protagonist, say those (in the target language, polished but faithful) "
    "instead of inventing others. Never let the protagonist make decisions, promises or moves the player did not choose."
)
