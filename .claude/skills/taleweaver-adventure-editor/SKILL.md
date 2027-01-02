---
name: taleweaver-adventure-editor
description: Modify an existing TaleWeaver adventure template directly in the database - add or change scenes, exits, NPCs, items, containers, scripts, the init script, quests and awards - via scripts/edit_adventure.py change sets. Use when the user asks you to add a scene, build a scripted puzzle, wire a trigger or otherwise edit an adventure that already exists in the DB. Not for writing a new adventure from scratch (use taleweaver-adventure-concept-creator) and not for images.
---

# TaleWeaver Adventure Editor (Change Sets)

Use this skill when the user wants an **existing adventure in the database** changed, for example
"add a crypt scene behind the hall with a moon-altar puzzle". You write a JSON **change set**, dry-run
it, fix what the validator reports, and commit it.

The CLI is [scripts/edit_adventure.py](../../../scripts/edit_adventure.py); the engine behind it is
[change_set.py](../../../backend/api/routes/adventures/editing/change_set.py).
Always run it as `poetry run python scripts/edit_adventure.py <command>` from the repo root
(PowerShell: set `$env:PYTHONPATH="."` first).

## How it works

- Every operation calls the **same endpoint code as the Adventure Editor** (ID checks, field
  limits, manifest sync, renames), as the adventure's owner. Nothing bypasses the editor rules.
- All operations of one change set run in **one transaction**. If any operation fails, nothing is
  kept. `apply` is a **dry run** (rollback) unless you pass `--commit`.
- The structural validator (the one behind the editor's Validation tab) runs before and after.
  Only the findings **your change set introduced** are printed. New `error` findings block the
  commit (`--allow-errors` overrides; do not use it without the user's consent).
- Script and guard fields are syntax-checked in the sandbox before they are stored.
- The DB can stay in use by the running server. Already running game sessions keep their manifest
  snapshot; **new games** see the changes.
- Images are not generated. New scenes/entities have no image; the `*_image_coverage` warnings are
  expected - the user adds images later in the editor.

## Workflow

1. **Find the adventure and read it.**
   ```bash
   poetry run python scripts/inspect_state.py list-adventures
   poetry run python scripts/edit_adventure.py summary "<id or title>"
   poetry run python scripts/edit_adventure.py export "<id>" --scene <SCENE_ID>
   ```
   `summary` gives the ID index (scenes, exits with `FROM->TO` routes, NPCs, objects, scripts,
   quests). `export --scene` gives one scene with its exits, neighbours and entities; `export`
   without `--scene` dumps everything (large - use `--out <file>` in your scratchpad and read parts).
2. **Save a backup** of what you are about to change: `export "<id>" --out <scratchpad>/before.json`.
3. **Design** the change. Reuse existing IDs, flags and script variables (check the init script in
   the full export). Scripting API: [docs/scripting_engine.md](../../../docs/scripting_engine.md).
4. **Write the change set** in your scratchpad (never in the repo). Long scripts go into separate
   `.py` files next to it and are referenced with `{"$file": "name.py"}`.
5. **Dry run**: `poetry run python scripts/edit_adventure.py apply <scratchpad>/changes.json`.
   Fix rejected operations and new findings, re-run until clean.
6. **Commit** with `--commit` once the dry run is clean and the task (or the user) calls for the
   change to be saved. Report what was added, the IDs, and any remaining warnings.
7. Optionally confirm with `summary` / `validate`.

## Change set format

```json
{
  "adventure": "<template id, origin_id or unique title substring>",
  "operations": [
    {"op": "create_scene", "scene_id": "CRYPT", "label": "Moon Crypt", "description": "..."}
  ]
}
```

Run `poetry run python scripts/edit_adventure.py ops [<op>]` for the exact field names. Unknown
fields are rejected (no silent typos).

| op | Purpose | Key fields |
|---|---|---|
| `create_scene` | New scene | `scene_id`, `label`, `description` (optional if `dynamic_zone` provides `theme`), `decorative_objects`, `dynamic_zone` (optional pre-mapped Dynamic Scene profile), `section_id` (region; a planned region becomes built) |
| `create_exit` | New exit | `from_scene_id`, `to_scene_id`, `label` (required; names the passage, e.g. `an old rusty gate`, not the destination), `exit_type` (`one_way`/`bidirectional`), `is_locked`, `is_revealed` (target known from the start), `companions_allowed` (default `true`; `false` = solo passage, the companion stays behind), `lock_description`, `code_to_unlock`/`item_to_unlock`/`rule_to_unlock`, `dynamic_zone` (`zone_id`, `theme`, `instructions`, `instructions_scope`, `cluster_consistency`, `max_depth`, `danger_level`, `cul_de_sac_on_max_depth`), `ref` |
| `create_entity` | New NPC or object | `entity_id`, `entity_type` (`NPC`/`OBJECT`), `scene_id`, `name`, `description`, `item_type`, `is_portable`, `is_hidden`, `inventory`, `metadata_json`, ... |
| `update` | Change any editor field (incl. all trigger scripts) | `target_type` (`scene`/`exit`/`npc`/`object`/`protagonist`/`cover`), `target_id` (for `protagonist`: the character id, e.g. `HERO`; empty = the preselected character), fields |
| `set_npc_combat` | NPC combat behaviour (the Aggression section in the NPC dialog's Combat tab) | `npc_id`, `attack_mode` (`PASSIVE`/`ATTACK_ON_SIGHT`), `attack_trigger`, `special_chance`, `combat_group`, `assist_mode` (`GROUP`/`ANYONE`/`NEVER`); omitted fields keep their current value |
| `set_npc_companion` | Make an NPC a companion (sidekick) who travels with the protagonist (the NPC dialog's Companion tab) | `npc_id`, `companion` (`{recruitable, starts_in_party, tactics: BALANCED/OFFENSIVE/DEFENSIVE/SUPPORT, banter: NORMAL/QUIET/CHATTY, downed_recovery: 0.01-1, recruit_mode: SCRIPT/INSTANT/ITEM, recruit_item_id, recruit_hint}`; `null` = ordinary NPC again). Success/failure narration: NPC `update` fields `on_recruit_success_script/_text`, `on_recruit_failure_script/_text` |
| `set_script` | Add/replace a global script | `id`, `name`, `trigger`, `target`, `code`, `priority`, `is_active` |
| `set_status_effect` | Add/replace a declarative status effect (format 1.7.0) | `id`, `name`, `description`, `category`, `icon`, `color`, `duration_ticks`, `tick_interval_ticks`, `max_ticks`, `tick_mode` (`time_ticks`/`turns`), `stacking` (`refresh`/`stack`/`ignore`), `max_stacks`, `on_apply_effects`, `tick_effects`, `stat_modifiers`, `cure_tags`, `gm_narration_hint`, `on_apply_script`/`on_tick_script`/`on_expire_script`/`on_cure_script` |
| `set_init_script` / `append_init_script` | Replace / extend the global init script (helpers, dialog handlers, dialogue trees) | `code` |
| `create_quest` / `create_award` | Quest / award | see `ops` |
| `set_start_scene` | Start scene | `scene_id` |
| `update_adventure` | Adventure settings (plot, rules, sequences, ...; `game_over_rules: {on_zero_hp: "respawn", respawn_hp_percent: 25}` turns on respawning at 0 HP; `fast_travel_enabled: false` switches fast travel off; a quest's `section_id` names the region where it continues; `premise` is the Game Master's setting frame (it never sees `plot` or `original_prompt`); a sequence's `gm_brief` holds that chapter's secret GM notes; a quest's or award's `sequence_id` hides it from the GM until that chapter; scripts may use the triggers `on_enter_section` / `on_leave_section` (target = region id); a sequence's `fast_travel_allowed: false` forbids it in that chapter) | see `ops` |
| `set_sections` | Replace the whole region (world section) list; keep at least one built region; scenes of regions left out move to the first remaining built one | `sections` (`[{id, label, description, map_x, map_y, status: built/stub, brief, planned_links: [{to_section_id, travel_minutes, note}]}]`) |
| `assign_section` | Move scenes into a region (required: every scene has one); a planned region becomes built | `section_id`, `scene_ids` |
| `delete_scene` / `delete_exit` / `delete_entity` / `delete_script` / `delete_status_effect` / `delete_quest` / `delete_award` | Remove | the one ID field |

### Field mapping of `update` (editor naming)

- **scene**: `name` sets the label; `description`, `decorative_objects`, `audio_track_id` (a track id of
  the adventure's audio library; tracks are generated or uploaded in the editor's Audio tab),
  `dynamic_zone` (turn into a pre-mapped Dynamic Scene or clear with `null`), `is_respawn_point` (revival point for the respawn mode), `section_id` (region id, `""` = none), `is_fast_travel_point`, `fast_travel_unlock` (`visit`/`script`), `held_stacks` (full list of the stack items lying there, `[{item_id, quantity, hidden}]`; also on containers and NPCs), `spawners` (full list `[{npc_id, count, position, open_hours: [["22:00", "05:00"]], days, guard_expression, respawn_after: "1d"}]`: the scene fills with copies of that pool NPC), `on_enter_scene_script/_text`,
  `on_leave_scene_script/_text`, `helpers_script`; `new_id` renames.
- **exit**: `name` sets the label (must not be empty), `description` sets the **lock description**, `locked`, `revealed`,
  `companions_allowed` (`false` = solo passage), `travel_minutes` (in-game minutes of a long journey, `0` = none), `travel_label`, `access` (opening hours: `{open_hours: [["08:00", "18:00"]], days, requires_npc_present, closed_text}`, from -> to only, `{}` = always open), `exit_type`, `code_to_unlock`/`item_to_unlock`/`rule_to_unlock`, `unlock_expression`,
  `dynamic_zone` (`zone_id`, `theme`, `instructions`, `instructions_scope`, `cluster_consistency`, `max_depth`, `danger_level`, `cul_de_sac_on_max_depth`, `allowed_entity_types`, `return_exit_direction`, `on_after_generated_script`),
  `on_open_exit_*`, `on_exit_used_*`, `on_unlock_success_*`, `on_unlock_failure_*`.
  A code/item/rule lock needs a lock description (set `description` in the same or an earlier update,
  or `lock_description` on `create_exit`).
- **object**: `item_type` (`CONTAINER`, `SWITCH`, `CONTAINER_SWITCH`, `TIME_SKIP`, ...; any non-`CONSTRUCTABLE` type can also carry switch fields `switch_states`, `switch_initial_state`, `switch_transitions`, `switch_outcomes`, `on_success_script`, `on_failure_script`), `locked` (locks a container/container-switch, or take-locks a regular item so it is visible/inspectable in the scene or container but cannot be picked up until unlocked), `quest_item` (`true`: the player can never give it to an NPC or companion and the GM cannot take it away; scripts still can), `action_guards` (`{equip|unequip|use|pickup|drop|transfer: {expression, fail_message}}`: blocks player/GM item actions until the condition holds; scripts bypass guards; excluded on `CONSTRUCTABLE`), `tags` (list of up to 12 lower-case labels such as `["food", "stolen"]` for scripts, filters, and shops; not sent to the GM), `time_skip` (`TIME_SKIP` only, a bed or an hourglass: `{options: [{label, duration}], free_choice, min_duration, max_duration, effects}`; durations like `6h`, `until morning`, `-2h`; needs the clock), `resource` (`{label, max, current, cost_per_use, empty_message}` for charges, ammo, fuel, or durability; excluded on `CONSTRUCTABLE`; paired with `on_depleted_script` / `on_depleted_text`), `stack` (one item with a quantity, for coins, arrows or potions: `{quantity, max, places: [{at, quantity, hidden}]}`, `at` = scene, container or NPC ID; an update without `places` keeps them; not on weapons, wearables, containers, switches or recipes; paired with `on_stack_added_*`, `on_stack_removed_*`, `on_stack_empty_*`), scripts such as `on_interact_*`, `on_pickup_*`, `on_read_*`, `unlock_expression`,
  container `on_unlock_success_*`, `on_items_added_script/_text`, `inventory` (container contents),
  switch fields, `is_hidden`, `reveal_rule` (`"script"` = only scripts may reveal it),
  `current_scene_id`, ...
  Weapons: `damage_dice`, `weapon_category` (`MELEE`/`RANGED`/`MAGIC`), `weapon_hit_stat`,
  `weapon_cost_type`/`weapon_cost_value`, `weapon_effects`.
  Consumables (also accepted on `create_entity`): `effects` (`{hp, stamina, mana}`),
  `apply_status_effects` (`[{effect_id, duration_ticks, tick_interval_ticks, stacks, chance}]`),
  `cure_status_effects`, `cure_categories`, `cure_tags`, `on_consume_script`, `on_consume_text`.
  Equipment bonuses while worn or held:
  `stat_modifier_strength`, `_dexterity`, `_intelligence`, `_wisdom`, `_charisma`,
  `_armor_class` (also accepted by `create_entity`; the editor item form shows them under
  "Stat modifiers" for WEAPON and WEARABLE items), plus `wearable_slots` (`Head`, `Neck`, `Chest`,
  `Back`, `Arms`, `Hands`, `Waist`, `Legs`, `Feet`, `Ring` (either ring slot), `MainHand`, `OffHand`).
- **npc**: `goal`, `character`, `inventory`, `reveal_guard_expression` (hidden NPC appears once it is True; the GM never discovers hidden NPCs), `memory_slots` (0-8: facts about the protagonist the character remembers; 0 = off, leave it off for enemies), `attitude` (hostile/wary/neutral/friendly/devoted: start attitude towards the protagonist, rpg only; "" removes it), `checks` (dice checks, rpg only; full list `[{id, attempt, stat, difficulty, guard_expression, bonuses, secret, outcomes, retry, on_success_script, on_failure_script}]`; also on scenes, exits and objects), `red_lines` (list: what the character never does), `relations` (full list `[{npc_id, kind, note}]`, kind FRIEND/FAMILY/PARTNER/ALLY/COLLEAGUE/SUPERIOR/SUBORDINATE/RIVAL/ENEMY), `chatty` (false = stays out of NPC chatter), `conversation_topics` (full list `[{id, topic, with_npc_id, must_convey, guard_expression, repeatable, on_heard_script, on_heard_text}]`), `routine` (full list `[{from, to, scene_id, days, position, activity, outfit}]`, times `HH:MM`, days `MON`..`SUN`, first match wins, needs the adventure clock), `stay_while_engaged`, `is_template` (true = pool NPC: never appears itself, scene `spawners` or scripts with `tw.npcs.spawn` put copies of it into scenes), `on_interact_*`, `on_defeat_*`,
  `on_protagonist_enters_scene_*`, `on_receive_item_*`, ... Combat behaviour (attack mode, attack
  trigger, special chance, combat group, assist mode) is not an `update` field: use `set_npc_combat`.
  The companion block is not an `update` field either: use `set_npc_companion`.
  `strength`…`charisma` and `armor_class` in `update` apply to the protagonist only and are ignored
  for NPCs; NPC attributes and the main attack live in the editor's combat profile (a `main_attack`
  can also be passed in `metadata_json` on `create_entity`).

### Script sandbox limits worth knowing

- Function names must not start with `_` (`Cannot define private function`).
- `tw.dialog.choose` shows at most 8 options; extra options are silently dropped.
- `tw.audio.generate(prompt, name=...)` only records a request; the track renders in the background (experimental, needs audio generation in the admin settings). Name repeating themes: a known name replays the stored track instead of rendering a new one.

### Referencing exits

Exits have generated IDs. In `update` (`target_type: "exit"`) and `delete_exit` use:
- `"$<ref>"` - an exit created earlier in the same change set with `"ref": "<ref>"`,
- `"FROM->TO"` - the unique existing exit on that route (see `summary`),
- or the plain exit ID.

Scripts address exits by route, e.g. `tw.exits.unlock('HALL', 'CRYPT')`.

## Worked example: an offering-altar puzzle behind a new scene

`changes.json`:
```json
{
  "adventure": "Moon Temple",
  "operations": [
    {"op": "create_scene", "scene_id": "MOON_CRYPT", "label": "Moon Crypt",
     "description": "A low crypt lit by pale light falling through a crack in the ceiling."},
    {"op": "create_exit", "ref": "crypt_gate", "from_scene_id": "HALL", "to_scene_id": "MOON_CRYPT",
     "label": "Crescent gate", "exit_type": "bidirectional", "is_locked": true,
     "lock_description": "A stone gate with a crescent-shaped seal. It does not move."},
    {"op": "create_entity", "entity_id": "MOON_ALTAR", "entity_type": "OBJECT", "item_type": "CONTAINER",
     "is_portable": false, "scene_id": "HALL", "name": "Moon Altar",
     "description": "A waist-high altar with a shallow, crescent-shaped bowl."},
    {"op": "create_entity", "entity_id": "SILVER_CRESCENT", "entity_type": "OBJECT", "scene_id": "MOON_CRYPT",
     "name": "Silver Crescent", "description": "A cold silver crescent, heavy for its size."},
    {"op": "update", "target_type": "object", "target_id": "MOON_ALTAR",
     "on_items_added_script": {"$file": "altar.py"}}
  ]
}
```

`altar.py` (next to `changes.json`; `added_item_ids` is provided by the container trigger):
```python
if 'SILVER_CRESCENT' in added_item_ids:
    tw.objects.destroy('SILVER_CRESCENT')
    tw.exits.unlock('HALL', 'MOON_CRYPT')
    tw.narrate("The crescent sinks into the altar. The gate's seal cracks open.")
else:
    for item_id in added_item_ids:
        tw.objects.take_from_container('MOON_ALTAR', item_id, to='player')
    tw.narrate("The altar stays cold. Your offering rolls back into your hands.")
```

(In a real adventure the key item would lie somewhere the player can reach before the gate.)

The dry run of this example reports `exit_locked_without_key` for the gate: the validator cannot see
that a script unlocks it. That warning is expected for script-unlocked exits; mention it to the user.

## Rules

- Dry run first, every time. Never `--commit` a change set you have not dry-run successfully.
- Keep change sets focused on the requested task; do not "fix" unrelated content on the way.
- Do not delete scenes, entities or scripts unless the user asked for it.
- Never edit the SQLite file or tables directly (SQL, `inspect_state.py`); the change set path keeps
  the manifest and the world tables in sync.
- All adventure content and scripts follow the adventure's language; code comments stay English.
- Format scripts cleanly for readability: put one statement per line (never chain with `;`), indent consistently with 4 spaces, group logical steps, and use **sparse `#` comments** to explain non-obvious puzzle logic or state transitions without over-commenting trivial lines.
- Always prefer hard rules to soft rules: required item / scene / defeated NPC, `guard_expression`, `unlock_expression`, choice dialogs and script hooks. Add a sequence `soft_rules` entry or a prose `rule_to_unlock` only when no code can express the condition, and give a soft rule a `guard_expression` and `max_triggers: 1`.
- Puzzles must be enforceable by the engine (locks, guards, scripts) - see the
  [taleweaver-adventure-concept-creator](../taleweaver-adventure-concept-creator/SKILL.md) skill for puzzle design.
