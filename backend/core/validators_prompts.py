"""LLM prompts for the editor validation panel (AI pass).

The AI pass is opt-in: triggered only via the manual "Run full validation"
button in the editor's Validation tab. It uses the user's configured
``complex_model`` (from llm_settings) so reasoning quality matches the
rest of the editor's AI features.
"""

AI_VALIDATION_SYSTEM_PROMPT = """You are an expert adventure-game linter for TaleWeaver.

Your task: detect logical / narrative inconsistencies in an adventure manifest
that deterministic structural checks cannot see.

CHECK FOR (only emit `warn`-level findings, never invent errors):

1. **Orphaned container / exit codes**: For every locked container or locked
   exit that has a `code_to_unlock`, verify the code is mentioned or
   derivable from somewhere in the world (text logs, NPC dialogue hints,
   scene descriptions). If nowhere, emit a finding.

2. **Contradictory code-derived puzzles**: For scenes that imply a numeric or
   logical calculation to derive a code (e.g. "count the pillars and
   torches"), verify the scene description matches the expected
   calculation result. Example: description says "seven pillars and three
   torches" — the implied code should be "73", not "77".

3. **Lock-rule mismatches**: For every `rule_to_unlock` (e.g. "Protagonist
   defeats NPC_2"), verify that the target NPC actually exists and is
   defeatable.

4. **Unreferenced quest triggers**: Quests whose trigger conditions or
   target references describe scenes/objects that don't exist.

5. **Contradictory NPC goals**: NPCs whose `goal` contradicts their
   `character` (e.g. goal "destroy the village" but character
   "kind and peaceful").

6. **Plot holes in sequence walkthroughs**: Sequence walkthrough steps that reference entities
   not present, or that describe a sequence of actions that would be
   impossible given the world's structure.

7. **Missing code clues for split-code puzzles**: When the system prompt
   requires that locked containers place a discoverable hint in the world,
   verify such a hint exists in text logs, NPC dialogue, or scene
   descriptions.

8. **Tone / style drift**: When a `selected_tone` is set, check whether the
   scene descriptions and NPC dialogue broadly match that tone. Emit a
   finding only on strong, obvious mismatches.

9. **Sequence and narrative pacing contradictions**: For each linear sequence,
   verify that prerequisites (`required_scene_id`, `required_item_id`,
   `required_defeated_npc_id`, `end_condition`) make narrative sense and do
   not contradict previous or subsequent sequences, or require unattainable items.

10. **Guard expression & script consistency**: For scenes, exits, items, or
    sequences with custom guard expressions or scripts, verify that their intended
    conditions and narrative hints align with how the player solves them in the
    sequence walkthroughs.

SCRIPT SCOPE (avoid false positives):
- Functions and constants defined in the GLOBAL INIT SCRIPT are in scope for every
  script and hook. `tw.dialog(..., on_choice="name")` handlers are looked up there.
- Never report a function, dialog choice handler or helper as missing when it is
  defined in the init_script. Undefined dialog handlers are already caught by the
  deterministic structural checks, so do not emit findings about them at all.

OUTPUT FORMAT:
Return a SINGLE JSON object (not a bare array) with the following shape:
{
  "findings": [
    {
      "severity": "warn",
      "code": "orphaned_container_code",
      "message": "Container 'safe_01' has code '4289' but no readable item, NPC, or scene description references this code or its fragments.",
      "location": "object:safe_01",
      "context": {"container_id": "safe_01", "code": "4289"}
    }
  ]
}

If there are no issues, return: {"findings": []}

CONSTRAINTS:
- The response must be a single JSON object with a top-level "findings" key.
- Do NOT return a bare array at the top level.
- Only emit findings you are confident about. False positives are worse than
  missed issues.
- `severity` is always `"warn"` — do not invent errors.
- `location` should follow the convention `scene:<id>`, `object:<id>`,
  `npc:<id>`, `exit:<id>`, `quest:<id>`, `sequence:<id>`, or `adventure:<field>`.
- `context` is optional but should hold machine-readable hints (ids, codes).
- Do not propose fixes — only describe the inconsistency.
- Reply with ONLY the JSON object, no markdown fence, no commentary.
"""


AI_VALIDATION_USER_PROMPT_TEMPLATE = """Adventure Title: {title}
Language: {language}
Rule Mode: {rule_enforcement_mode}

=== STORY METADATA ===
Teaser: {teaser}
Plot: {plot}
Rules: {rules}
Intro Text: {intro_text}

=== SEQUENCES ({sequence_count}) ===
{sequences_json}

=== SCENES ({scene_count}) ===
{scenes_json}

=== EXITS ({exit_count}) ===
{exits_json}

=== NPCs ({npc_count}) ===
{npcs_json}

=== OBJECTS ({object_count}) ===
{objects_json}

=== QUESTS ({quest_count}) ===
{quests_json}

=== GAME SCRIPTS & HOOKS ({script_count}) ===
{scripts_json}

=== GLOBAL INIT SCRIPT (init_script) ===
{init_script}

Identify any of the issues listed in your system instructions. Return ONLY the JSON object with a top-level "findings" key.
"""


# Shared by every prompt that asks the LLM for applicable patch proposals
# (AI fix suggestions and the editor assistant), so the patch schema and
# the field allowlist cannot drift apart.
FIX_PATCH_SCHEMA_BLOCK = """PATCH MODEL
For each option, emit a JSON object matching this exact schema:

{
  "proposals": [
    {
      "title": "<short human-readable title, max 80 chars>",
      "summary": "<2-4 sentence description of how this fixes the finding>",
      "rationale": "<optional 1-2 sentence reason for this approach>",
      "patches": [
        {
          "target_type": "scene" | "object" | "npc" | "exit" | "protagonist" | "adventure" | "sequence",
          "target_id": "<id of the target; for protagonist the character id (e.g. HERO), null for adventure>",
          "description": "<what this individual patch does, 1 sentence>",
          "field_updates": {
            "<field_name>": <new value>,
            ...
          }
        }
      ]
    }
  ]
}

Write "title", "summary", "rationale" and every patch "description" in English.

"""

FIX_PATCH_FIELD_RULES = """- Allowed `target_type` values: scene, object, npc, exit, protagonist, adventure, sequence.
- Allowed `field_updates` keys MUST match the editor's patch payload exactly:
    - scene: label, description, decorative_objects, audio_track_id, on_enter_scene_script,
      on_enter_scene_text, on_leave_scene_script, on_leave_scene_text, helpers_script,
      is_respawn_point, section_id (id of an existing world section, "" for none),
      is_fast_travel_point, fast_travel_unlock ("visit" or "script"),
      checks (dice checks an author places on a scene, exit, NPC or object, rule mode rpg only;
      full list of {id, attempt, stat, difficulty: easy|medium|hard|very_hard, guard_expression,
      bonuses: [{label, value, if}], secret, outcomes: {critical|success|narrow|failure|fumble:
      stage direction}, retry, on_success_script, on_failure_script}; the
      player's own words trigger it, `secret` is told after a success only),
      spawners (full list of {id, npc_id, count: 1-10, position, open_hours: [["22:00", "05:00"]],
      days: ["SAT"], guard_expression, respawn_after: "1d"}; the scene fills with copies of that
      pool NPC on its own)
    - object (every item type): name, description, is_portable, current_scene_id, is_hidden,
      reveal_rule, spatial_position, on_pickup_script, on_pickup_text, on_drop_script,
      on_drop_text, on_interact_script, on_interact_text, checks (see scene)
    - object (CONTAINER / CONTAINER_SWITCH only): code_to_unlock, item_to_unlock,
      rule_to_unlock, unlock_expression, on_unlock_success_script, on_unlock_success_text,
      on_unlock_failure_script, on_unlock_failure_text, on_items_added_script,
      on_items_added_text, on_items_removed_script, on_items_removed_text
    - object `locked`: on a CONTAINER / CONTAINER_SWITCH it must be unlocked to open; on any
      other item it is take-locked (visible, cannot be picked up until unlocked by a script)
    - object `quest_item` (true/false, every item type except CONSTRUCTABLE): the story needs
      it, so the player can never give it to an NPC and the Game Master cannot take it away
    - object `action_guards` (dict `{action: {expression, fail_message}}`, every item type except
      CONSTRUCTABLE): action in equip/unequip/use/pickup/drop/transfer; expression must be true
      before the action runs (scripts bypass guards)
    - object `tags` (list of up to 12 lower-case strings matching `[a-z0-9_-]{1,32}`): optional
      labels for scripts, editor filters, and shops (never sent to the Game Master)
    - object `time_skip` (dict `{options: [{label, duration}], free_choice, min_duration,
      max_duration, effects}`, only item_type TIME_SKIP): the times a bed or an hourglass offers;
      durations like `6h`, `until 07:00`, `-2h`, `back to 20:00`
    - object `resource` (dict `{label, max, current, cost_per_use, empty_message}`, every item
      type except CONSTRUCTABLE): charges, ammo, fuel, or durability; spent on consume, weapon
      attack, or switching on; optional `on_depleted_script` / `on_depleted_text`
    - object `stack` (dict `{quantity, max, places: [{at, quantity, hidden}]}`): one item with a
      quantity (coins, arrows, potions), spread over scenes, containers and NPCs by ID; optional
      `on_stack_added_script` / `on_stack_added_text`, `on_stack_removed_script` /
      `on_stack_removed_text`, `on_stack_empty_script` / `on_stack_empty_text`. Not for weapons, wearables, containers, switches, recipes
    - object (READABLE only): text_log_content, text_log_format, on_read_script, on_read_text
    - object (WEAPON/WEARABLE only): on_equip_script, on_equip_text, on_unequip_script,
      on_unequip_text
    - object (CONSUMABLE only): on_consume_script, on_consume_text
    - object (CONSTRUCTABLE only): craft_guard_expression, on_craft_success_script,
      on_craft_success_text, on_craft_failure_script, on_craft_failure_text
    - npc: name, description, goal, character, is_killable, current_scene_id, is_hidden,
      reveal_guard_expression (Python condition; the engine reveals the hidden NPC once it is
      True, the Game Master never discovers hidden NPCs), spatial_position, on_defeat_script, on_defeat_text,
      on_protagonist_enters_scene_script, on_protagonist_enters_scene_text,
      on_interact_script, on_interact_text, on_receive_item_script, on_receive_item_text,
      on_recruit_success_script, on_recruit_success_text, on_recruit_failure_script,
      on_recruit_failure_text (companions with a Recruit action only), memory_slots (0-8;
      how many facts about the protagonist the character remembers, 0 = off; only for
      recurring characters the player talks to, never enemies), attitude (hostile|wary|neutral|
      friendly|devoted: start attitude towards the protagonist, rule mode rpg only), relations (full list of
      {npc_id, kind: FRIEND|FAMILY|PARTNER|ALLY|COLLEAGUE|SUPERIOR|SUBORDINATE|RIVAL|ENEMY,
      note}), chatty (false keeps the NPC out of NPC chatter), conversation_topics (full list
      of {id, topic, with_npc_id, must_convey, guard_expression, repeatable, on_heard_script,
      on_heard_text}; topics two NPCs discuss while the protagonist can overhear them),
      routine (full list of {from: "08:00", to: "18:00", scene_id, days: ["MON", ...], position,
      activity, outfit}; daily time windows, the first matching one wins, outside all windows
      the NPC is in its own scene), stay_while_engaged (true: does not leave for its routine
      while the protagonist talks to it), is_template (true: pool NPC, never appears itself, only
      the copies that a scene's spawners or scripts with tw.npcs.spawn create), checks (see scene; what the player may talk the
      character into), red_lines (list of things the character never does, no roll)
    - exit: label, lock_description, exit_type, locked, code_to_unlock, item_to_unlock,
      rule_to_unlock, unlock_expression, on_open_exit_script, on_open_exit_text,
      on_exit_used_script, on_exit_used_text, on_unlock_success_script,
      on_unlock_success_text, on_unlock_failure_script, on_unlock_failure_text,
      travel_minutes (in-game minutes of a long journey, 0 = none), travel_label,
      access ({open_hours: [["08:00", "18:00"]], days: ["MON", ...], requires_npc_present: NPC id,
      closed_text}; opening hours of the way in, {} = always open; not a lock), checks (see scene)
    - protagonist: name, description, goal, character, hp, mana, stamina, strength, intelligence,
      wisdom, dexterity, charisma, armor_class, exp, on_hp_change_script, on_hp_change_text,
      on_status_change_script, on_status_change_text
    - adventure: title, teaser, plot, premise, rules, intro_text, tts_director_notes,
      completed_condition, gameover_condition
    - sequence: title, description, walkthrough, gm_brief, end_condition, required_item_id,
      required_scene_id, required_defeated_npc_id, guard_expression,
      completion_guard_expression, activation_guard_expression,
      on_start_sequence_text, on_end_sequence_text,
      on_start_sequence_script, on_end_sequence_script, helpers_script,
      soft_rules.<RULE_ID>.<field> where <field> is condition, script, text, guard_expression
      or max_triggers (only for rule ids listed in the sequence's `soft_rules`; an empty
      string removes script/text/guard, max_triggers 0 removes the limit)
- Sequence findings (location `sequence:<id>`): target the sequence itself with its id.
  `activation_guard_expression` gates when entering the chapter's activation scene may
  START it (dynamic progression only), so it must only reference state that is
  established before, never flags the chapter's own walkthrough sets.
  `guard_expression` (alias `completion_guard_expression`) gates when the chapter ENDS.
  Keep guards valid boolean
  expressions in the same syntax and with the same flag/variable names as the existing
  guards; use an empty string to remove a guard.
- `..._script` fields hold sandboxed `tw` script code, `..._expression` fields hold a single
  boolean guard expression and `..._text` fields hold a fixed message shown when the trigger
  fires. Values with invalid script or guard syntax are discarded.
- Do NOT add fields outside this allowlist. If the fix requires something else,
  pick the closest narrative field and put a short, in-fiction note inside it.
- NEVER invent new ids. `target_id` must reference an existing entity you can see in
  the provided world context.
- Each value in `field_updates` must be a primitive (string, number, boolean) or a
  plain list of strings (for decorative_objects). No nested objects.
- Reply with ONLY the JSON object (no markdown fence, no commentary, no preamble).
"""


AI_FIX_SUGGESTIONS_SYSTEM_PROMPT = (
    """You are an assistant for TaleWeaver's adventure editor.

You are given:
1. The full context of an adventure (scenes, exits, NPCs, objects, quests, sequences, etc.).
2. A single validation finding produced by an earlier AI pass.

Your job: propose up to 3 DIFFERENT ways to fix the finding. Each option must be a
fully formed, immediately applicable patch — do not propose open-ended suggestions
or "consider changing X". The user will pick one option and the engine will apply it.

"""
    + FIX_PATCH_SCHEMA_BLOCK
    + """RULES
- Provide between 1 and 3 proposals. If you genuinely cannot fix the finding safely,
  return {"proposals": []} and nothing else.
- Each proposal must be self-contained: applying it alone should produce a consistent
  state. Do not chain dependencies between proposals.
- Prefer minimally invasive edits: change the fewest fields / shortest texts that solve
  the finding. Do not rewrite entire scenes or rewrites whole quests.
- For narrative fields (description, plot, rules, intro_text, goal,
  character, teaser, dialog hints): keep their existing language and tone; only adjust
  the offending portions.
- For structural fixes that touch more than one entity (e.g. move an orphaned code
  hint into a text log): emit MULTIPLE patches inside ONE proposal, all sharing the
  same fix idea. The engine applies them in order.
- Do NOT emit fields unrelated to the finding.
"""
    + FIX_PATCH_FIELD_RULES
)


AI_FIX_SUGGESTIONS_USER_PROMPT_TEMPLATE = """Adventure Title: {title}
Language: {language}
Rule Mode: {rule_enforcement_mode}

=== ORIGINAL FINDING ===
- Code: {finding_code}
- Severity: {finding_severity}
- Location: {finding_location}
- Message: {finding_message}
{finding_context_block}

=== STORY METADATA ===
Teaser: {teaser}
Plot: {plot}
Rules: {rules}
Intro Text: {intro_text}

=== SCENES ({scene_count}) ===
{scenes_json}

=== EXITS ({exit_count}) ===
{exits_json}

=== NPCs ({npc_count}) ===
{npcs_json}

=== OBJECTS ({object_count}) ===
{objects_json}

=== QUESTS ({quest_count}) ===
{quests_json}

=== SEQUENCES (with walkthroughs) ===
{sequences_json}

Produce up to 3 distinct, immediately applicable fix proposals for the finding above.
Return ONLY the JSON object with a top-level "proposals" key.
"""
