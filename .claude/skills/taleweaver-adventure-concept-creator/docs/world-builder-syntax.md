# World-Builder Blueprint Syntax

> New to blueprints? Start with the [Blueprint Manual](world-builder-blueprint-manual.md). This page is the complete reference.

TaleWeaver's World-Builder reads structured tags in the **Story Idea & Context** field. With them you can pin down anything from the chapter outline to single NPC stats, triggers and scripts. **Every part is optional.** Whatever you leave out, the World-Builder fills in itself, so a blueprint can be one `[Sequence]` line or a nearly complete adventure.

## How it works

1. **Pre-flight check.** When you click *Generate*, the backend parses the blueprint and checks script syntax, guard expressions, IDs and value types. Errors (with line numbers) stop the generation before any LLM call is made. Warnings, such as a referenced ID that is not declared, do not.
2. **Generation.** The LLM receives your premise text plus the blueprint as structured JSON. It must create every declared entity with exactly the given ID.
3. **Enforcement.** After generation, every *fixed* value is written back over the LLM output. Scripts, soft rules, abilities, exits, sidequests and awards that the LLM dropped are re-created from the blueprint. Missing scenes, NPCs and items are logged as violations.

## General rules

| Syntax | Meaning |
| :--- | :--- |
| `[Kind: ID] Name` | Starts a block. The text after the tag is the name (`?` = let the AI name it, `~Name` = only a suggestion). |
| `key: value` | **Fixed** value, guaranteed to end up in the adventure. |
| `key: ~value` | **Hint**: passed to the AI as a suggestion. |
| `key: ?` | Explicitly left open for the AI (same as omitting the key). |
| `key: \|` | Multi-line value (scripts, long texts). The following, deeper indented lines belong to it, up to the next tag line such as an indented `[Rule: ...]`. |
| `@ID` | Reference to another entity inside free text. It is checked like any other reference. |
| any other line | Free text: the entity's description or design notes for the AI. |

- Text **before the first tag** is the premise (world, tone, twist plan, design rules).
- **IDs** are normalized to `UPPER_SNAKE_CASE` (`old man` → `OLD_MAN`). `[Scene: 1] Damp Cell` gets the ID `DAMP_CELL`. You can also write the ID in brackets after the name: `[Scene: 1] Damp Cell (CELL)`.
- Keys are case-insensitive, and spaces or hyphens count as underscores (`Goal Item:` = `goal_item:`).
- Unknown keys are treated as free text, so a prose line like `Note: ...` is safe.
- Lists are comma-separated: `inventory: ROPE, LANTERN`.
- Booleans accept `yes/no`, `true/false`, `on/off`.
- Scripts use the sandboxed `tw` API (`tw.vars`, `tw.flags`, `tw.player`, `tw.npcs`, `tw.objects`, `tw.exits`, `tw.story`, `tw.game`, `tw.dialog`, ...). See the scripting reference in the editor.
- The Story Idea is limited to 50,000 characters.
- **Markdown (`.md`) format is fully supported** alongside bracketed tags (or mixed freely):
  - **Headings as tags:** `## [Scene: CELL] Brig Cell` or pure Markdown headings like `## World`, `## Protagonist: Mara Voss`, `## Scene: CELL — Brig Cell` (using `—`, `–`, `-` or `:` between ID and name), `## Exit: CELL -> CORRIDOR — a jammed door`, `## Sequence: 1 — Break Out`, `### Rule: BRIBE — The player convinces @WARDEN`.
  - **Child nesting via sub-headings:** A deeper Markdown heading under a sequence (`### Script: TIMER` under `## Sequence: 1`) attaches the script to that sequence just like two-space indentation does.
  - **Bullet & bold/code keys:** `- **in**: \`CORRIDOR\``, `- **hp**: \`~80\``, or `` - `code`: 4711 `` work identically to `in: CORRIDOR`.
  - **Fenced code blocks for scripts:** Write a fenced ```` ```python ... ``` ```` block right after `key:` (or `key: |`), or directly inside a `[Script]` / `## Script:` or `### Rule:` block without needing `code: |` indentation.
  - **Section headers & dividers:** A top-level `# Adventure Title` sets the blueprint title, and organizational headings (`## Locations`, `## Characters`), horizontal rules (`---`) and HTML comments (`<!-- ... -->`) are ignored so they never pollute entity descriptions. You can also import `.md` files directly via the **Load .md** button in the World-Builder UI.

## Tags and keys

### `[World]`
`language`, `image_style`/`style`/`visual_style` (custom image style instruction or catalog ID/name), `tone`/`narrative_tone` (custom narrative tone instruction or catalog ID/name), `age_rating` (`0`, `6`, `12`, `16`, or `18`, or aliases like `pg-13`, `mature`), `content_warnings` (comma-separated: `mild_humor`, `suggestive_themes`, `fantasy_violence`, `mild_horror`, `horror`, `strong_language`, `substance_use`, `graphic_violence`, `sexual_content`; the validator warns with `content_rating_missing` when neither `age_rating` nor `content_warnings` is set), `content_guidelines` (alias `content_rules`: the author's own content rules, up to 1000 characters, that every narration follows on top of the age rating, e.g. `No blood; defeated opponents flee instead of dying.`), `plot` (your overview of the whole arc; the Game Master never sees it), `premise` (alias `setting`: the Game Master's setting frame for the whole game, up to about 1200 characters: world, era, tone, starting situation and goal, no twists; see [What the Game Master knows](specs/gm_context.md)), `rules`, `intro`, `teaser`, `cover` (English image keywords), `title_audio`/`title_song` (ID of a `[Audio]` track: the title track played on the adventure's library tile), `intro_cutscene` (alias `cutscene`: ID of a `[Cutscene]` shown right after a session starts, before the first chapter's), `win_cutscene` (aliases `victory_cutscene`, `completed_cutscene`: ID of a `[Cutscene]` shown when the adventure is won, before the victory card), `game_over_cutscene` (aliases `gameover_cutscene`, `lose_cutscene`, `defeat_cutscene`: ID of a `[Cutscene]` shown on game over, before the game-over card), `win`, `lose` (narrative conditions), `win_guard`, `lose_guard` (exact expressions), `at_zero_hp` (`game_over` default, or `respawn`: the protagonist wakes up at the last revival point instead of dying, see [Respawn](specs/adventure_format.md#respawn)), `respawn_hp` (share of max HP after waking up, e.g. `25%`), `npc_chatter` (`off` default / `rare` / `normal` / `lively`: NPCs talk with each other on their own, see [NPC conversations](#npc-conversations)), `gossip` (yes = NPCs with memory pass on what they know about the protagonist), `fast_travel` (no = no fast travel in this adventure; default yes), the resting rules `resting`, `rest_command`, `rest_range`, `rest_recovery`, `rest_effects`, `rest_cures`, `rest_min` (see [Resting and time skips](#resting-and-time-skips)), `init_script` (script), `progression` (`linear` or `dynamic`, see [Sequence progression](#sequence-n-title)), `dynamic_scene_images` (`off`/`inherit`/`simple`/`hq`), `dynamic_npc_images` (`off`/`simple`/`hq`), `dynamic_item_images` (`off`/`simple`/`hq`), `dynamic_audio` (`inherit`/`empty`/`generate`), `dynamic_model` (`mechanics`/`narration`/`world_builder`, default `mechanics`), `dynamic_max_npcs` (`0`–`5`, default `2`), `dynamic_quotes` (`yes`/`no`).
Selectable heroes (see [`[Hero]`](#hero-id-name)): `hero_selection` (`fixed` / `choose`; several heroes imply `choose`), `default_hero` (ID of the preselected hero, default the first `[Protagonist]`), `hero_tags` (tags the adventure reacts to), `hero_sources` (who players can play: `adventure` = the prepared heroes, `library` = only their own characters, `both` = the player picks; `prepared` / `own` work too), `library_heroes` (yes = `both`), `portrait_redraw` (yes = offer redrawing an own character's portrait), and the limits for own characters `hero_attributes` (`3-18`), `hero_budget` (sum of the six attributes), `hero_hp`, `hero_stamina`, `hero_mana` (`60-120`).

### `[Protagonist] Name`
`role`, `goal`, `character`, `appearance`, `teaser` (line on the hero selection card), `tags` (comma-separated, e.g. `thief, night-owl`), `hp`, `mana`, `stamina`, `str`/`dex`/`int`/`wis`/`cha`/`ac` (or the full stat names), `inventory` (item IDs), `weapon`, `offhand`, `armor` (item IDs), `on_hp_change`, `on_status_change` (+ `_text` variants).
Nested `[Ability: ID] Name` blocks define special actions and nested `[Talent: ID] Name` blocks define non-combat talents (see below).
The first `[Protagonist]` is the first playable character (ID `HERO`); its items are its own. Every hero has its own items, stats, abilities and triggers.

### `[Hero: ID] Name`
A further playable character the player may choose at session start. Every `[Protagonist]` block after the first is read as a `[Hero]`; its ID comes from `(ID)` after the name or from the name. Keys: those of `[Protagonist]` (including its own `inventory`, `weapon`, `offhand`, `armor`, `on_hp_change`, `on_status_change`), plus `description` and `voice`; nested `[Talent]` and `[Ability]` blocks work too. `HERO` is taken by the first `[Protagonist]` and `GHOST` is reserved. Texts that must fit every hero use `{hero}` and `{hero_role}` (see [Selectable protagonists](specs/selectable_protagonists.md)).

### `[Kit]`
The first `[Protagonist]`'s starting items: `inventory`, `weapon`, `offhand`, `armor` (item IDs; the same as on `[Protagonist]`, `[Kit]` wins). Further heroes list their own items in their `[Hero]` block. The old `extra: <tag> -> ITEMS` line is an error: give each hero its items directly.

### `[Scene: ID] Name`
`decor` (up to 7 decorative objects, comma-separated), `audio` (ID of a `[Audio]` track that plays in this scene), `section` (ID of the `[Section]` region the scene lies in; alias `region`), `fast_travel` (yes = fast travel point, alias `waypoint`; the player can travel back here from anywhere once it is unlocked), `fast_travel_unlock` (`visit` default: on first entry, or `script`: only `tw.game.unlock_fast_travel`), `respawn` (yes = revival point: in respawn mode the protagonist wakes up at the last one reached; alias `revival_point`), `on_enter`, `on_enter_text`, `on_leave`, `on_leave_text`, `helpers` (script: functions and constants every script can call, see [Scene Helpers](scripting_engine.md#scene-helpers-helpers_script)).

**Dynamic scenes (`[DynamicScene: ID] Name` or `[Scene: ID]` with `dynamic: yes`):**
Creates a pre-mapped scene node whose authored exits and pre-placed static NPCs/objects stay intact, while its narrative description, ambience, visuals/audio, and procedural encounters are generated on first player entry. Supports `dynamic` (`yes`/`no`), `zone`/`dynamic_zone`/`zone_id` (slug, optional; defaults from scene ID), `theme`/`zone_theme` (atmospheric prompt; also fallback `description`), `danger`/`danger_level` (`peaceful`/`low`/`medium`/`high`/`deadly`/`random`), `max_npcs` (`0`–`5`), `audio_mode`/`dynamic_audio` (`inherit`/`empty`/`generate`), `generation_model`/`dynamic_model` (`mechanics`/`narration`/`world_builder`), `allowed_entities`, `instructions`/`prompt`/`zone_instructions` (optional freeform prompt or Blueprint blocks), `instructions_scope`/`scope` (`once`/`first_scene`/`max_depth`/`all_scenes`), `cluster_consistency`/`consistency` (`yes`/`no`, default `yes`), and `on_after_generated`/`on_after_generated_script`. Multiple `[DynamicScene]` nodes and dynamic `[Exit]` passages sharing a `zone_id` share cluster consistency. Unvisited pre-mapped Dynamic Scenes keep their details hidden in the player's travel overlay until entered.

```text
[DynamicScene: FOREST_CLEARING] Mossy Clearing
theme: Mist-shrouded ancient oak glade with rune-carved standing stones
danger: medium
zone: whisper_woods
cluster_consistency: yes
```

### `[Exit: FROM -> TO] label`
Use `->` for an exit (the AI decides the direction rules) or `<->` to force a two-way passage.
`via`/`label`, `locked`, `revealed` (yes = the target scene is known from the start), `lock` (description), `code`, `key_item`, `rule` (soft narrative condition), `guard` (expression), `bidirectional`, `one_way`, `companions` (no = solo passage, the companion stays behind; `solo: yes` is the same), `travel` (travel time of a long way, e.g. `8h`, `2h 30m`, `1d`; alias `travel_time`), `travel_label` (description of the journey, e.g. `two days by ship`), `open_hours`, `open_days`, `open_with`, `closed_text` ([opening hours](#opening-hours)), `check` ([dice checks](#dice-checks)), `on_unlock`, `on_unlock_fail`, `on_open`, `on_use` (+ `_text` variants).
Setting `code`, `key_item`, `rule` or `guard` implies `locked: yes`.

#### Opening hours

A closed shop is not a locked puzzle door. These keys close an exit at certain times without locking it:

```text
[Exit: STREET <-> BAKERY] a glass door
open_hours: 06:00-12:00, 14:00-18:00
open_days: mon-sat
open_with: MARA
closed_text: The shutters are down.
```

- `open_hours`: up to four spans `HH:MM-HH:MM`; a span may cross midnight (`22:00-04:00`) and then belongs to the day it starts on.
- `open_days`: `mon-fri`, `sat, sun`, `weekdays`, `weekend`; missing = every day. Weekdays need a start date for the clock, otherwise the hours apply every day (warning `exit_days_without_date`).
- `open_with`: only while this character is visible, undefeated and in one of the exit's two scenes. Goes well with a [daily routine](#npc-daily-routines). Works without the clock.
- `closed_text`: what the player is told; the next opening time is added.

The rule applies from the first scene to the second. The way back is always free, so nobody gets locked in. An exit can be both locked and closed: `key_item` (without `locked: no` it also locks the exit) opens it at any hour while the key is carried. Closed exits show "closed, opens 08:00" on the exit tile and the map, and fast travel does not use them.

Hours need the clock: without it they do nothing (warning `exit_hours_without_clock`). A generated adventure with opening hours gets the clock switched on. In the World-Editor the rule is on the exit's **Lock & Access** tab. Scripts use `tw.exits.set_access` (see [scripting_engine.md](scripting_engine.md#twexits)); details: [exit_opening_hours.md](specs/exit_opening_hours.md).

**Dynamic exits (procedural exploration zones):**
Use `[Exit: FROM -> ZONE_ID] label` or `[Exit: FROM -> ?] label` with `theme:` to create an uncharted procedural zone that expands on entry without failing missing-scene validation:
`dynamic_zone`/`zone`/`zone_id` (slug, optional if `TO` is the zone ID), `theme` (visual & atmospheric prompt, required for dynamic exits), `max_depth`/`depth` (1–10, default 3), `danger`/`danger_level` (`peaceful`/`low`/`medium`/`high`/`deadly`/`random`, default `medium`), `max_npcs` (`0`–`5`, optional per-exit override), `audio`/`audio_mode`/`dynamic_audio` (`inherit`/`empty`/`generate`, optional per-exit music override), `generation_model`/`dynamic_model` (`mechanics`/`narration`/`world_builder`, optional per-exit LLM tier override), `cul_de_sac`/`cul_de_sac_on_max_depth` (`yes`/`no`, default `yes`), `allowed_entities` (comma-separated: `hostile_npc`, `friendly_npc`, `scenery`, `container`, `consumable`), `return_direction`, `instructions`/`prompt`/`zone_instructions` (optional freeform generation prompt or fenced Blueprint blocks defining containers, weapons, NPCs, etc. for the cluster), `instructions_scope`/`scope` (`once` default — apply once per cluster so unique loot/NPCs are not duplicated in every depth; `first_scene` — depth 1 only; `max_depth` — climax depth only; `all_scenes` — apply at every depth; on entry the engine plans the cluster as a mini-adventure and turns these instructions into a separate brief and sub-theme per room), `cluster_consistency`/`consistency` (`yes`/`no`, default `yes`; passes the global adventure theme, root dynamic exit theme, and already-generated cluster scenes/NPCs/items to keep the cluster coherent — set `no` to reduce token usage), `on_after_generated` (script hook). Target scene IDs for dynamic exits use deterministic `DYN_*` pseudo-names and remain hidden in the player's travel overlay until visited.

**NPCs and items placed in a dynamic zone:** an `[NPC]` or `[Item]` (and its shortcuts such as `[Container]`, `[Weapon]`) with `in: ZONE_ID` (the zone ID of a dynamic exit) is not created with the world; it appears in the zone when the player explores it, **always**, exactly once per cluster, even beyond `max_npcs` and the object limit. `depth` picks the room: a number (`1`–`10`, capped at the zone's `max_depth`) or `max` (the deepest room); without `depth` it appears in the first room generated (depth 1). All other keys work as usual; the World-Builder only learns that these entities wait in the zone. In the editor they are the exit's **Placed NPCs & items** field (`dynamic_zone.required_entities`).

```text
[Exit: HALL -> IRON_MINES] a collapsed mine shaft
theme: Abandoned dwarven iron mine, flooded ore tracks
max_depth: 3

[NPC: FOREMAN] Ghost Foreman
in: IRON_MINES
depth: max
type: BEING
A pale shade who still counts the carts.

[Item: MINE_KEY] Rusty Lift Key
in: IRON_MINES
depth: 2
```

```text
[Exit: TOWN_GATE -> ?] a collapsed iron mine shaft
zone: iron_mines
theme: Abandoned dwarven iron mine, flooded ore tracks, spider webs, decaying timber
max_depth: 3
danger: medium
cul_de_sac: yes
cluster_consistency: yes
```

Every exit has a label. Give it in the tag (`[Exit: HALL <-> CRYPT] a heavy oak door`), or leave it out and the AI writes one. The exit tile shows the label on both sides of a two-way exit, with `→ Target scene` below it only once the player has visited that scene; unexplored targets are not named on the tile. With `revealed: yes` the target counts as known from the start: the tile shows its image and `→ Target scene`, and the map shows the scene, before the player has been there (a signposted door, a gate with a view). Only locked exits carry a badge on the tile. Hovering a tile opens a popup with the label, the target's image and where the exit leads, once that is known.

Write the label as the passage itself, not as the way: `an old rusty gate`, `a narrow spiral staircase`, not `Way to the Combat Lab` or `Back to the hall`. A two-way exit shows the same label in both scenes, and the game already adds the target. The World-Builder AI follows the same rule for the labels it writes.

### `[NPC: ID] Name`
`in` (scene ID, or the zone ID of a dynamic exit, see [NPCs and items placed in a dynamic zone](#exit-from---to-label)), `depth` (only with `in: ZONE_ID`: room depth `1`–`10` or `max`), `position`, `type` (`HUMANOID`, `BEING`, `ANIMAL`, `MONSTER` — `HUMANOID` and `BEING` speak intelligible full sentences in narration and can deliver dynamic transition quotes; `ANIMAL` and `MONSTER` use non-verbal sounds and gestures only), `goal`, `character`, `appearance`, `notes`, `hp`, `mana`, `stamina`, `str`/`dex`/`int`/`wis`/`cha` (or the full stat names, 1-30, default 10), `ac` (armor class, default 10), `main_attack` (see below), `moves` (yes/no), `allowed_scenes`, `attackable`, `killable`, `hidden`, `reveal_guard` (Python condition; the hidden NPC appears once it is True, see [Hidden entities](#hidden-entities-and-reveal)), `inventory`, `weapon`, `armor` (both **deprecated**, see below), `attack` (`passive` / `on_sight`), `attack_when_holding` (item), `attack_after_scene`, `attack_after_defeat`, `attack_guard`, `special_chance`, `group` (combat group), `assist` (`group` / `anyone` / `never`), `companion` (yes = can travel with the protagonist), `in_party` (yes = in the party from the start), `tactics` (`balanced` / `offensive` / `defensive` / `support`), `banter` (`normal` / `quiet` / `chatty`), `downed_recovery` (share of max HP after being downed, e.g. `0.25` or `25`), `memory` (NPC memory slots 1-8, see [NPC memory](#npc-memory)), `attitude` (`hostile` / `wary` / `neutral` / `friendly` / `devoted`, see [NPC attitude](#npc-attitude)), `check` (repeatable) and `red_line` (repeatable, see [Dice checks](#dice-checks)), `relation` (repeatable, `ID = kind | note`), `chatty` (no = stays out of NPC chatter), `topic` (repeatable conversation topic, see [NPC conversations](#npc-conversations)), `on_defeat`, `on_meet` (player enters the NPC's scene), `on_interact`, `on_receive_item` (the player gave the NPC items; `received_items` / `received_item_ids` in scope) (+ `_text` variants).

**Main attack.** `main_attack: Name | dice | category | stat | cost: <resource> <n> | effects: <effects>` configures the NPC's standard attack without any item. Only the name is required; the other parts may come in any order: damage dice (default `1d6`), `melee` / `ranged` / `magic` (default melee), the attack-roll stat (`str`, `dex`, `int`, ...; default `dex`), `cost: stamina 5` (default free) and `effects:` in the weapon `hit_effects` format.

```text
[NPC: GATE_GUARD] Gate Guard
in: GATE
str: 14
dex: 11
ac: 16
main_attack: Halberd | 1d10 | melee | str | cost: stamina 5
```

`weapon` and `armor` (equipped item IDs) are **deprecated**. They still work as a fallback (an NPC without `main_attack` fights with its weapon item, and armor bonuses still count), but the parser warns. Use `main_attack` and `ac` instead.

`killable: no` is the editor's **NPC can be damaged** switch turned off: the NPC never loses HP (scripts, Game Master, combat), cannot be defeated and cannot be fought.

**Combat groups.** When a fight starts, every attackable NPC in the scene is part of the encounter, but only some of them fight. `group: BANDITS` puts NPCs into a combat group (any tag; it is normalized to an upper-case ID): when one member fights, the other members in the same scene join right away, and attacking an idle member later pulls its whole group in. `assist` sets when an NPC joins a fight it was not attacked in:

| `assist` | Joins when |
|---|---|
| `group` | a member of its group fights (default for NPCs with a `group`) |
| `anyone` | any fight starts in its scene (guard dog, berserker) |
| `never` | never; it only fights when the protagonist attacks it directly (default for NPCs without a `group`) |

NPCs that do not fight are **bystanders**: the battle dialog lists them in a collapsed *Bystanders* section, away from the enemy cards. They take no turns, and the fight is won once every engaged enemy is down. `attack: on_sight` NPCs always fight, and their group joins them.

```text
[NPC: VAREK] Varek the Bandit Chief
in: ROAD
group: bandits
attack: on_sight

[NPC: GRIM] Grim
in: ROAD
group: bandits

[NPC: HOUND] Varek's Hound
in: ROAD
assist: anyone

[NPC: MIRA] Mira the Peddler
in: ROAD
```

Varek attacks on sight, and Grim and the hound join in. Mira stays a bystander until the player attacks her. In the World-Editor, the **Stats** tab of a character holds HP, stamina, mana, the attributes and AC; every other combat setting (the **NPC can be damaged** switch, aggression, combat group, *Joins a fight*, main attack and special attacks) is in the **Combat** tab. Movement and inventory have their own tabs. Scripts can change both settings during a game (`tw.npcs.set_combat_group`, `tw.npcs.set_assist_mode`, see [scripting_engine.md](scripting_engine.md#twnpcs)).

#### NPC attitude

```text
[NPC: BROM] Brom the Gatekeeper
in: GATE
attitude: wary
```

`attitude` says how the character feels about the protagonist at the start: `hostile`, `wary`, `neutral`, `friendly` or `devoted` (rule mode RPG only). It changes in play. Each step makes dice checks on this character easier or harder by 2. When the protagonist first turns to the character, insults it or does it a favour, the game rolls how it reacts, unless an `on_interact` trigger or a choice already decides that. A reaction never starts a fight; for that, give the character an `attack_guard` such as `tw.npcs.get("BROM").attitude <= -2`. Leave the key out for monsters and extras.

#### Dice checks

```text
[NPC: BROM] Brom the Gatekeeper
in: GATE
check: Talk Brom into naming the secret way in | cha hard | id: secret_way | bonus: The captain's letter = 2 if tw.player.has_item('LETTER') | secret: A loose stone behind the altar opens the crypt. | fumble: Brom calls the guard. | on_success: tw.flags.set('knows_crypt', True)
red_line: Lets anyone through the gate at night
```

`check` (repeatable; NPC, item, scene and exit; rule mode RPG only) is something the player may attempt in their own words. The first part says what they try, the other parts follow after `|` in any order:

- attribute and level, e.g. `cha hard`: `easy`, `medium` (default), `hard`, `very hard`; without an attribute: charisma.
- `id`, `guard` (the check exists while the condition is true), `retry` (may be repeated although nothing changed).
- `bonus: label = number` or `bonus: label = number if <guard>` (repeatable, -4 to 4).
- `secret`: what a success reveals. The Game Master learns it only then, so keep it out of the descriptions.
- `critical`, `success`, `narrow`, `failure`, `fumble`: a short stage direction for that result.
- `on_success`, `on_failure`: inline scripts; `check["grade"]` holds the result.

`red_line` (repeatable, NPC only) names something the character never does, whatever the player says.

Use checks sparingly and never put the only way forward behind one: the dice may fail. A check never opens a lock by itself; let `on_success` do that. The validator warns when a chapter waits for a flag that only one check sets (`check_blocks_main_path`), when a repeatable check costs nothing (`check_without_consequence`) and when the rule mode is not RPG (`checks_need_rpg`). In the World-Editor the goals and red lines are on the character's **Conversations** tab. Details: [dice_checks.md](specs/dice_checks.md).

#### NPC memory

```text
[NPC: BRAN] Bran the Innkeeper
in: INN
memory: 4
```

`memory: <1-8>` lets a character keep that many short facts about the protagonist across scenes: the name the protagonist told it, a deal or promise, an important topic, how the protagonist treated it. The Game Master writes them while the protagonist talks to the character; a known topic is updated in place, and when all slots are full the oldest fact is forgotten. Each fact is one short English sentence (at most 120 characters), and at most 3 facts are stored per player message.

The facts are only sent to the AI while the character is in the protagonist's scene, but every slot still costs prompt tokens. Give memory to recurring characters the player talks to more than once (quest givers, allies, rivals, companions: 2-4 slots, a companion up to 6) and leave it off for enemies, monsters and extras. The validator warns about memory on an NPC that attacks on sight (`npc_memory_on_hostile`). In the World-Editor the setting is **Memory** on the character's main tab. Scripts read and write the same facts with `tw.npcs.remember`, `recall`, `recalls`, `forget` and `memories` (see [scripting_engine.md](scripting_engine.md#twnpcs)), e.g. a guard `tw.npcs.recalls('BRAN', 'player_name')`.

Characters without memory still remember the current scene's conversation. No character knows the protagonist's name, deeds or goals unless it witnessed them, has them in its memory, or the plot, the rules or its description establish that they know each other.

#### NPC conversations

```text
[World]
npc_chatter: normal
gossip: yes

[NPC: GUARD_A] Gerd
in: GATE
relation: GUARD_B = colleague | shares night shifts with him
topic: the cellar door | with: GUARD_B | convey: the cellar door stays unlocked after midnight | id: cellar_door

[NPC: GUARD_B] Hanno
in: GATE
relation: GUARD_A = colleague
memory: 2
```

Present characters always react to each other inside a normal narration. Three settings add conversations between NPCs:

- **Relations** (`relation: ID = kind | note`, repeatable): how this character sees another one: `friend`, `family`, `partner`, `ally`, `colleague`, `superior`, `subordinate`, `rival` or `enemy`, with an optional reason (max. 80 characters). Relations are one-sided. The narration gets them as NPC RELATIONS for characters present together.
- **Chatter** (`npc_chatter` on `[World]`): with `rare`, `normal` or `lively` two present characters talk with each other on their own after five, three or two player actions in a scene that addressed no character; `normal` and `lively` also start a short talk when the protagonist enters a scene. The engine decides when (no extra AI call): the narration gets a CONVERSATION BEAT direction for two to four lines the protagonist overhears. Players switch chatter off in the in-game settings (Narrator tab). The command `/listen` always lets two present characters talk, even with chatter off; Enter on an empty input in the play view sends it once. The **ear button** next to the play view's input (shortcut `Alt+L`, or `/listen on` / `/listen off`) switches a listening mode on, announced with a system message in the story: the client sends `/listen` again and again, each time after the previous lines were read aloud (without auto-speech after a short reading pause), and the same two characters go on with their conversation instead of starting a new one. Every step is a normal turn (the clock ticks). It runs until the player switches it off again with the button or `Alt+L`; meanwhile all other input is locked. It also ends when a dialog or fight starts or nobody here can talk any more; a system message tells why it stopped. Only conscious, visible `HUMANOID` / `BEING` characters take part; `chatty: no` keeps a character out (a guard on duty), a companion with `banter: quiet` never starts one, and nothing happens during a fight, an open choice or the opening prologue.
- **Topics** (`topic: <text> | with: ID | convey: <clue> | id: <id> | guard: <expr> | on_heard: <script> | on_heard_text: <text> | repeatable`, repeatable key): what this character discusses with another one. An open topic of a present character comes up first in a conversation. It counts as heard when the engine hands it to the narration: the clue becomes a world memory ("Overheard: ..."), `on_heard` runs, then the `on_conversation_heard` scripts with the topic id as target. A heard topic does not come back unless it is `repeatable`. Use topics for clues the player can learn by listening; the validator reports unknown characters (`conversation_unknown_npc`) and topic ids used twice (`conversation_topic_duplicate_id`).
- **Gossip** (`gossip: yes` on `[World]`): at every in-game turn change, characters with [memory](#npc-memory) pass one fact about the protagonist to a related character in the same place (any relation except rival and enemy), marked as hearsay ("Heard from Gerd: ..."). Facts heard that way are not passed on again.

In the World-Editor the adventure settings are on **Logic → NPC conversations**; relations, chatty and topics are on the character's **Conversations** tab. Scripts use `tw.npcs.converse`, `relation`, `set_relation`, `topic_heard` and `mark_topic_heard` (see [scripting_engine.md](scripting_engine.md#twnpcs)).

#### NPC daily routines

```text
[NPC: MARA] Mara the Baker
in: MARA_HOME
routine: 09:00-13:00 = MARKET | selling pies | days: sat
routine: 05:00-14:00 = BAKERY | kneading dough | days: mon-fri | at: the oven | wears: a floury apron
routine: 19:00-22:00 = TAVERN | drinking with friends
stay_while_engaged: yes
```

`routine: <from>-<to> = SCENE | activity | days: ... | at: ... | wears: ...` (repeatable, max. 12) puts the character in a scene for a time window; everything after the scene is optional.

- **Times** are `HH:MM`; a window may cross midnight (`22:00-06:00`) and then belongs to the day it starts on. `all day` covers the whole day.
- **Days**: `mon-fri`, `sat, sun`, `weekdays`, `weekend`. Without `days` the window is open every day. Weekdays need a start date for the clock (warning `routine_days_without_date`).
- The **first** matching line wins: write exceptions above the rule.
- Outside all windows the character is in its own scene (`in`).
- `stay_while_engaged: yes` keeps the character while the player is dealing with it.

Characters out of sight change place silently. In the player's scene they come in and take their leave visibly in the narration. A move by the Game Master or a script holds until the next window begins or ends. Routines stand still in a fight, while a choice is open and in chapters with `routines_paused: yes`; the active companion, hidden and defeated characters do not follow theirs.

Routines need the clock: without it they do nothing (warning `routine_without_clock`). A generated adventure with routines gets the clock switched on; the start time and date are set in the World-Editor. In the World-Editor the routine is on the character's **Movement** tab. Scripts use `tw.npcs.get('MARA').routine` (see [scripting_engine.md](scripting_engine.md#twnpcs)); details: [npc_routines.md](specs/npc_routines.md).

#### Pool NPCs

```text
[NPC: WOLF] Grey Wolf
in: RIVER_ROAD
type: ANIMAL
pool: yes
```

`pool: yes` makes the character a template: it never appears itself, only copies of it do. Use it for everyone who comes in numbers or comes back: wolves, guards, bandits, passers-by. Describe one nameless specimen. `in` only says where it belongs. A scene spawner (below) or a script with `tw.npcs.spawn` puts the copies into scenes.

A pool NPC that no spawner and no script names never shows up (warning `pool_npc_never_spawned`). Goals that need its defeat, exits that need its presence and `in_party` wait for a single character and do not work with one (warning `pool_npc_expected`). In the World-Editor the toggle **Pool NPC** is in the character's visibility settings, and the Characters page lists them under **NPC pool**.

#### Scene spawners

```text
[Scene: RIVER_ROAD] The River Road
spawn: WOLF x3 | hours: 22:00-05:00 | respawn: 1d | at: between the willows
spawn: PATROL | days: mon-fri | hours: 08:00-18:00 | if: tw.vars.get('war') == True
```

`spawn: NPC x<count> | <options>` on a scene keeps it filled with up to that many copies (1-10, default 1), without a script. All options are optional:

- `hours` (`22:00-05:00`, up to four spans separated by commas) and `days` (`mon-fri`): when they are there. Afterwards the living ones leave. Hours need the clock.
- `if`: a Python condition; while it is False, the copies are gone.
- `respawn`: time from a defeat until the copy is replaced (`8h`, `1d`, `2u`). Without it a defeated copy is not replaced.
- `at`: the place within the scene.

Whoever enters finds them there; while the player is present they visibly come and go. Nobody appears or leaves during a fight or while a choice is open, and no defeated copy gets up before the player's eyes. In the World-Editor the spawners are on the scene page under **Advanced**. For a one-time ambush use a script with `tw.npcs.spawn` (see [scripting_engine.md](scripting_engine.md#twnpcs)); details: [npc_pool.md](specs/npc_pool.md).

#### Hidden entities and `reveal`

`hidden: yes` makes an NPC or item start invisible.

**Items** become visible depending on `reveal`:

- `reveal: <condition>`: the Game Master reveals it when the condition is met (e.g. `reveal: The player searches the keeper's coat.`).
- no `reveal`: the default applies. The item is revealed when the protagonist searches the scene.
- `reveal: script`: **only scripts** reveal it (`tw.objects.reveal`, `.set_hidden(False)`), crafting and another item's `reveals`. The Game Master is not told about the item, and searching, narration or the discovery check never reveal it. Use this for things a console, a dialog or a puzzle script must bring in.

**NPCs** are never discovered by the Game Master (not by searching, not by speaking). They appear in two ways:

- `reveal_guard: <expression>`: a sandboxed Python condition. After every player message the engine checks it while the NPC is hidden in the protagonist's scene; as soon as it is True, the NPC appears (e.g. `reveal_guard: tw.player.has_item('LANTERN')` or `reveal_guard: tw.vars.get('bell_rung') == True`).
- scripts: `tw.npcs.reveal(id)` or the NPC proxy's `reveal()` / `set_hidden(False)`.

An NPC `reveal:` text from older adventures is kept on import and export but has no effect; the validator warns about it (`npc_reveal_rule_ignored`). In the World-Editor the guard is the **Reveal guard** field in the character's *Visibility* section.

### `[Item: ID] Name`
Shortcuts that also set the type: `[Readable: ...]`, `[Container: ...]`, `[Switch: ...]`/`[Mechanism: ...]`, `[ContainerSwitch: ...]`, `[Weapon: ...]`, `[Recipe: ...]` (CONSTRUCTABLE), `[Bed: ...]`/`[TimeSkip: ...]` (TIME_SKIP). `portable` defaults to `no` for STATIC and TIME_SKIP items, switches and container-switches and to `yes` for everything else; a `portable: yes` switch (e.g. a remote) can be taken and flipped from the inventory.
`in` (scene ID, or the zone ID of a dynamic exit), `depth` (only with `in: ZONE_ID`: room depth `1`–`10` or `max`), `position`, `type` (CONSUMABLE, WEARABLE, STATIC, CONSTRUCTABLE, PICKABLE, WEAPON, TOOL, KEY, READABLE, CONTAINER, SWITCH, CONTAINER_SWITCH, TIME_SKIP), `appearance`, `tags` (comma-separated lower-case labels, up to 12, 1–32 chars `[a-z0-9_-]`, spaces → `-`, e.g. `tags: food, stolen`; used by scripts, editor filters and shops, never sent to the GM by default), `slots` (where a WEARABLE or WEAPON can be equipped: `Head`, `Neck`, `Chest`, `Back`, `Arms`, `Hands`, `Waist`, `Legs`, `Feet`, `Ring` (either ring slot), `MainHand`, `OffHand`; older names such as `Finger` or `Wrist` still work), `hidden`, `reveal` (reveal condition; `script` = only scripts reveal it, see [Hidden entities](#hidden-entities-and-reveal)), `portable`, `locked` (for containers: requires unlocking to open; for all other items: **take-locked**, visible and inspectable in the scene or inside a container, but cannot be picked up until unlocked by a script), `quest` / `quest_item` (yes = **quest item**: the player can never give it to an NPC or companion and the Game Master cannot take it away; scripts still move it, so a hand-in uses e.g. `tw.player.transfer_item('LETTER', 'MAYOR')` in the NPC's `on_interact`), `code`, `unlock_item`, `unlock_rule`, `unlock_guard`, `contains` (item IDs), `min_items` / `max_items` (container / container-switch item slot bounds, e.g. `min_items: 3` and `max_items: 3` for a fuse box requiring 3 components, or `max_items: 1` for a microwave), `combine` (recipe ingredient IDs, `A + B`), `results`/`result` (item IDs the recipe produces), `keep` (ingredient IDs that are not consumed), `craft_guard`, `reveals` (item ID), `bonus` (`str+2, ac+1`), `heal`, `stamina`, `mana`, `damage` (dice, e.g. `1d8+2`), `cost` (`stamina 3` / `mana 5`), `category` (weapons: MELEE, RANGED, MAGIC), `hit` (weapons: attack-roll stat, default `dex`), `hit_effects` (weapons: extra effects on a hit, e.g. `target sta -1d4, self hp +2`), `text` (readable content, max 500 characters), `format` (DOCUMENT, SCROLL, BOOK, SIGN).
Hooks: `on_pickup`, `on_drop`, `on_equip`, `on_unequip`, `on_interact`/`on_use`, `on_unlock`, `on_unlock_fail`, `on_items_added` (container / container-switch: the player put items in; `added_items` / `added_item_ids` in scope), `on_items_removed` (container / container-switch: the player took or dropped items out; `removed_items` / `removed_item_ids` in scope), `on_read`, `on_depleted` (fires once when `resource` drops from `> 0` to `0`), `on_stack_added` / `on_stack_removed` / `on_stack_empty` (the carried quantity of a `stack` item changed; `quantity`, `old_quantity`, `amount` in scope), `on_craft`, `on_craft_fail` (+ `_text` variants).

Action guards (supported on every non-`CONSTRUCTABLE` item):
- `action_guard: <action> | <expression> [| fail: <message>]` (repeatable). Actions: `equip`, `unequip`, `use` (alias `consume`), `pickup` (aliases `pick_up`, `take`), `drop`, `transfer` (alias `give`). Enforces a sandboxed Python condition before the player or Game Master performs that action; scripts (`tw.player.*`, `tw.objects.*`) always bypass guards, and runtime errors fail open with a warning. Take-locks run before `pickup` guards, and `quest_item: yes` runs before `transfer` guards. In the editor, configure them under **Action guards** in the item's **Triggers** tab.

Resources (charges, ammunition, fuel, durability; supported on every non-`CONSTRUCTABLE` item):
- `resource: <Label>: <current>/<max> [| cost: <n>] [| empty: <message>]` (or `<Label>: <max>` to start full). `resource: stack <ITEM_ID> [| cost: <n>] [| empty: <message>]` uses up the carried pieces of a stack item instead, e.g. the arrows of a bow (`resource: stack ARROWS`). Multi-use consumables stay in inventory until empty; a weapon attack spends its cost only when stamina/mana suffice too; non-initial switch flips spend `cost_per_use` while returning to the initial state is free. `on_depleted` / `on_depleted_text` fires once when the resource drops from `> 0` to `0`. In the editor, use the item's **Resource** tab.

Stacks (one item with a quantity: coins, arrows, potions; not for weapons, wearables, containers, switches, recipes, STATIC and TIME_SKIP items):
- `stack: <quantity> [| max: <carry limit>] [| at: <ID> <quantity> [hidden]]` (repeat `at` for more places). The first number lies where the item itself is; `at` names a scene, container or NPC that holds more of it; `hidden` is for scenes. Picking some up adds to the carried stack. Scripts use `tw.player.quantity('COINS')`, `tw.objects.add_quantity`, `remove_quantity` and `move_quantity`. In the editor, use the item's **Stack** tab for the quantity and the carry limit, and **Stacks** on a scene, container or character for more places.

Switch keys (supported on `SWITCH`, `CONTAINER_SWITCH`, and any other non-`CONSTRUCTABLE` item type when `type:` is set explicitly — omitting `type:` still implies `SWITCH` or `CONTAINER_SWITCH`):
- `states: OFF, ON`, `initial: OFF`, optional `disabled_states: ON` (states that start locked/disabled until enabled via `tw.switches.enable_state(...)`), and optional `status_text: The microwave needs some electrical power first.` (hint shown inside the switch/container-switch panel; can be updated or cleared via `obj.set_status_text(...)` / `obj.clear_status_text()`). Each state is an **ID** used by scripts, transitions and gates: 1-15 characters, letters, digits, `_` and `-` (stored upper-case, e.g. `HALF-OPEN`). Add an optional **in-game text** (max. 20 characters) with `=`: `states: OFF=Dark, HALF-OPEN=Half open, ON=Lights on`. States without a text show their ID to the player.
- `transition: OFF -> ON | item: FUSE | code: 12 | guard: <expr> | rule: <text> | fail: <msg> | success: <msg> | script: <code> | on_fail: <code>` (repeatable; use `*` as the source state for "any")
- `on_success` (or `on_success_script` / `on_switch`) and `on_fail` (or `on_failure_script` / `on_switch_fail`): switch-level scripts executed whenever any transition on this switch succeeds or fails (`current_state` in scope).
- `outcome: ON -> flag: POWER_ON; unlock_container: FUSE_BOX; unlock_item: SODA_CAN` (repeatable; also supports `lock_item: ID`). To unlock an exit, set a flag and give the exit `guard: tw.flags.get('POWER_ON')`, or call `tw.exits.unlock('FROM', 'TO')` in a script.

`text:` implies READABLE, `states:` + container keys (`contains` / `on_items_added`) implies CONTAINER_SWITCH, `states:` alone implies SWITCH, and `combine:` or `results:` implies CONSTRUCTABLE.

A **CONTAINER_SWITCH** (`[ContainerSwitch: ID] Name` or `type: CONTAINER_SWITCH`) combines a container and a switch in a single entity (e.g. a microwave, beverage dispenser, or fuse box). In-game it appears in Room Discoveries like a container, and its switch control is integrated directly inside the open container panel next to the stored items.

A CONSTRUCTABLE is a **recipe**: a meta item that never appears in the game and therefore gets no image. It needs at least 2 `combine` ingredients and at least 1 `results` item. Results are regular items of any type; they are hidden automatically and revealed when the recipe is crafted. All ingredients are consumed except those listed in `keep`. The `craft_guard` and the `on_craft` / `on_craft_fail` hooks belong to the recipe.

**Companions.** A companion (sidekick) travels with the protagonist. Any companion key (`companion`, `in_party`, `tactics`, `banter`, `downed_recovery`, `recruit`, `recruit_item`, `recruit_hint`) makes the NPC a companion; `in_party: yes` puts it into the party when the game starts, next to the protagonist in the first scene. One companion is active at a time; with several `in_party` NPCs the first one travels along and the others wait in their scenes. The active companion follows the protagonist into every new scene, unless the exit (`companions: no` / `solo: yes`) or the active sequence (`companions: no`) is a solo section; then it waits where it is and follows again once the protagonist is back. `tactics`, `banter` and `downed_recovery` are stored for the companion's combat and narration behaviour.

How the player recruits a companion who is not in the party from the start is set with `recruit`: `script` (default; only a script recruits it, `tw.party.recruit`), `instant` (the NPC's **Recruit** context action makes it join at once) or `item` (the **Recruit** dialog asks for an item; only `recruit_item: <item ID>` convinces the NPC, which keeps the item; any other item, or none, fails and stays with the player). `recruit_hint` is the line the dialog shows. With `instant` or `item` the NPC card gets a softly glowing companion frame and an *Ally?* tag in the play view. Narrate the outcome with `on_recruit` / `on_recruit_text` (success; without either, the Game Master narrates how it joins) and `on_recruit_fail` / `on_recruit_fail_text` (wrong item); `offered_item_id` is in scope of both scripts. A companion that was in the party before rejoins through **Recruit** for free (no item, no recruit hooks): when another companion replaces it, it stays in its scene with the glowing frame, and an NPC that once accepted its item never asks again, even after being dismissed.

```text
[NPC: GRULL] Grull the Sellsword
in: TAVERN
companion: yes
recruit: item
recruit_item: RUM
recruit_hint: Nobody hires me sober. Bring me a bottle.
on_recruit_text: Grull uncorks the rum, takes a long pull and grabs his axe.
on_recruit_fail_text: Grull sniffs it and pushes it back. "That's not drink, friend."
```

```text
[NPC: LARA] Lara
in: GATE
companion: yes
in_party: yes
tactics: support

[Exit: GATE -> VENT] a narrow air vent
solo: yes
```

In the World-Editor, the companion settings and the On Recruit triggers are in the **Companion** tab of the NPC dialog, the solo switch is *Companions may follow* in the exit dialog and in the sequence dialog.

#### Resting and time skips

An item of the type `TIME_SKIP` lets the player pass time (a bed, a campfire, a shady tree) or turn
the clock back (an hourglass). It needs the in-game clock.

- `option: <text> | <duration>` (repeatable, up to 12): a ready-made choice. Durations: `6h`,
  `1h 30m`, `until 07:00`, `until morning`; back in time `-2h` or `back to 20:00`. The text may be
  left out.
- `free_time: <from> .. <to>`: the player may also pick any time in this range, e.g. `30m .. 12h` or
  `-12h .. 12h`.
- `rest_recovery: hp 10, stamina 20` (percent of the maximum per hour), `rest_effects: RESTED`,
  `rest_cures: TIRED` (status effect IDs), `rest_min: 6h` (a shorter rest changes no status
  effect). Without them the item uses the adventure's values.

The same four `rest_*` keys on `[World]` apply to every rest. `[World]` also takes `resting: no` (no
resting at all), `rest_command: no` (only items let time pass) and `rest_range: 1h .. 8h` (limits of
`/rest`). Scripts with `trigger: on_rest` run after every rest. Going back only moves the clock:
what happened stays. Details: [Resting](specs/resting.md).

```
[Bed: INN_BED] Creaky Bed
in: INN_ROOM
option: Sleep for 6 hours | 6h
option: Sleep until morning | until morning
rest_recovery: hp 10, stamina 15
rest_effects: WELL_RESTED
rest_min: 6h
```

### `[Sequence: N] Title`
At most **15** sequences. They are numbered 1..N in the order they appear.
`description` (or `lore` / `intro`: atmospheric premise shown in the chapter banner; must not contain spoilers or solutions), `goal_item`, `goal_scene`, `defeat` (hard completion rules), `guard` (completion expression), `end` (narrative end condition), `xp`, `walkthrough` (step-by-step puzzle solutions and actions), `gm_brief` (aliases `brief`, `gm`, `secret`, `secrets`, `gm_notes`: secret Game Master notes for this chapter only, such as what is true now and the twist that may come out here; the Game Master sees only the active chapter's brief, so a later twist belongs in the later chapter), `activation` (scene ID; aliases `activation_scene`, `start_in`: in dynamic progression, entering this scene starts the sequence if it is not completed yet, also while another one is active), `activation_guard` (alias `start_guard`: expression that must also be true when the `activation` scene is entered, e.g. `tw.sequences.is_completed('SEQ_1')`), `companions` (no = solo chapter: the companion does not follow into new scenes; `solo: yes` is the same), `respawn` (no = deadly chapter: 0 HP ends the adventure even in respawn mode), `fast_travel` (no = no fast travel while this chapter is active), `routines_paused` (yes = [daily routines](#npc-daily-routines) stand still while this chapter is active), `cutscene` (alias `start_cutscene`: ID of a `[Cutscene]` shown when the chapter starts), `on_start`, `on_end` (+ `_text` variants), `helpers` (script: the chapter's functions and constants, see [Sequence Helpers](scripting_engine.md#sequence-helpers)).
The free text becomes the chapter's description or walkthrough. When `walkthrough:` is provided, free text is treated as the lore description. Keep `description` spoiler-free.

**Sequence progression** is set with `progression:` in `[World]`:
- `linear` (default): completing a sequence starts the next one by number.
- `dynamic`: for hubs and open investigations. Completing a sequence only ends it; the next one starts when the protagonist enters its `activation` scene (and its `activation_guard`, if it has one, is true) or when a script calls `tw.sequences.start('SEQ_ID')`. A sequence that is still active is replaced, not completed. No sequence starts on its own, **not even the first one**: give every sequence an `activation` scene or a starting script. To open the game with a sequence, set its `activation` to the start scene.

In both modes, finishing the last sequence does not win the adventure; use `win` / `win_guard` or `tw.game.win()`.

```text
[World]
progression: dynamic

[Sequence: 1] The Archive
activation: ARCHIVE
activation_guard: tw.player.has_item('LIBRARY_CARD')
goal_item: LEDGER
```
Legacy keys still work: `Required Item:`, `Required Scene:`, `Defeat NPC:`, `End Condition:`.

Nested blocks (indent them for readability; they always belong to the **latest** sequence):
- `[Rule: ID] condition`: a soft rule judged by the GM. Keys: `when` (condition), `guard`, `max` (trigger limit), `script`, `text`.
- `[Script: ID] Name` (indented): a chapter script that only runs while this sequence is active. Keys: `trigger`, `target`, `at` (for `on_time_reached`), `code`.

### `[Script: ID] Name`
A global script (written at the start of a line, not indented). `trigger` (`on_init`, `on_enter_scene`, `on_interact`, `on_turn_start`, `on_turn_end`, `on_logic_pass_done`, `on_narration_done`, `on_time_reached`, `on_respawn`, `on_conversation_heard`, `on_rest`, `on_enter_section`, `on_leave_section`), `target` (entity ID, scene ID or, for the section triggers, the `[Section]` ID), `at` (only for `on_time_reached`: the elapsed in-game time, e.g. `90`, `2h 30m`, `1d`), `code`.

```
[Script: NIGHTFALL] Night falls
trigger: on_time_reached
at: 10h
code: tw.direct('Night has fallen: describe darkness and cold.')
```
Requires **Event Scripts** to be enabled in the generator settings.

### `[Sidequest: ID] Title`
`goal`, `impact`, `goal_item`, `goal_scene`, `defeat`, `guard`, `xp`, `region` (alias `section`: the `[Section]` where the quest continues; the Play-Agent sees it as a hint), `chapter` (alias `sequence`: the chapter the quest belongs to, as a number such as `2` or a chapter ID; the Game Master sees the quest from that chapter on, without it the quest counts for the whole adventure).

### `[Audio: ID] Name`
A track of the adventure's audio library (alias `[Track: ID]`). `prompt` is the English prompt for the music model: genre, instruments, tempo, mood; instrumental, no artist names or lyrics; ideally ending with a seamless-loop request. Scenes pick a track with `audio: ID`. The World-Builder only stores the prompt; the track is rendered in the editor's **Audio** tab.

### `[Cutscene: ID] Title`
A cut-scene: a narrated slide show shown over the whole play view (aliases `[Cut_Scene: ID]`, `[Cinematic: ID]`). **Every body line is one slide**: what the narrator says (read aloud when the player has auto-speech on). A line starting with `+` adds a further passage to the slide above it: the passages follow each other over the same picture (up to 6 per slide). Keys: `image N` (the image prompt of slide N, English, no text in the picture; slides without one get a prompt from their text), `style` (alias `image_style`: an image style for these slides only, a style name such as `comic book` or a free description; empty = the adventure's style), `audio` (ID of an `[Audio]` track that plays during the cut-scene). At most 12 slides. A chapter shows it when it starts with `cutscene: ID`, `[World]` makes it the adventure's opening, victory, or game-over cut-scene with `intro_cutscene: ID`, `win_cutscene: ID`, or `game_over_cutscene: ID`; scripts play it with `tw.cutscene.play("ID")`. The images are drawn when the adventure is generated with scene images, or later on the editor's **Cut-scenes** page.

```text
[Cutscene: INTRO] The Crimson Debt
style: comic book
audio: DREAD_THEME
The village of Ashford burns inside a ring of black fire.
+ Nobody in Ashford remembers who lit it.
On the hill, a shadow wolf waits for its debtor.
image 1: a medieval village ringed by black fire at night, seen from a hill

[Sequence: 1] The Debt
cutscene: INTRO
```

### `[Section: ID] Label`
A region of the world map that groups scenes of a large world (alias `[Region: ID]`). The body text is its description; the Game Master sees it while the player is in the region. Keys: `position` (`x, y` in percent of the world map, 0-100), `status` (`built` default, or `stub`/`planned`: a region without scenes yet, hidden from players), `brief` (directions for building a planned region later), `links` (planned routes of a planned region with an optional travel time, e.g. `HARBOR_TOWN 8h, MINES 2d`). Scenes join a region with `section: ID`; a scene without one goes into the first built region, and an adventure without `[Section]` gets one default region named after it. Regions gate nothing; locks stay on exits. See [World sections](specs/world_sections.md).

**Region mode.** In the Region Builder's region idea a blueprint describes one new region of an existing adventure: existing ids may be referenced but not declared again, an exit must touch a new scene, scenes may not name another region, `[World]`, `[Protagonist]`, `[Audio]` and `[Section]` blocks are ignored, and chapters are numbered from 1 within the region. See [Region Builder](specs/region_builder.md), section 6.

### `[Award: KEY] Title`
`tier` (bronze, silver, gold, negative), `requires`, `goal_item`, `goal_scene`, `defeat`, `guard`, `chapter` (alias `sequence`: as for quests, the Game Master sees the award from that chapter on).

Award keys of newly generated adventures are stored in upper case (`brass lever` becomes `BRASS_LEVER`). Granting matches keys case-insensitively, so `tw.awards.grant('brass_lever')` still finds `BRASS_LEVER`, and older adventures keep their stored keys.

### `[Ability: ID] Name` (inside an NPC or the Protagonist)
`kind` (ATTACK, HEAL, UTILITY), `category` (MAGIC, MELEE, RANGED, SOCIAL, OTHER), `cost` (`mana 10`), `stat`, `dc`, `damage` (`2d6` or `12`), `heals` (`self` or `ally`: with `kind: HEAL`, `ally` heals the caster's party partner, i.e. the companion when the protagonist casts it and the protagonist when a companion casts it), `area` (`single`, `splash`, `splash 2`, `all`), `save` (`dex`, `wisdom`, ...), `spare_passive` (yes/no), `outcome`, `locked`, `unlock_item`, `unlock_scene`, `unlock_defeat`, `unlock_guard`, `unlock_text`, `on_success`, `on_fail` (+ `_text` variants).

**Area abilities** (protagonist only; NPC abilities always hit one target): `area: all` hits every
engaged enemy, `area: splash` (or `splash 2`) hits the target plus 1 (or 2) neighbours in the
encounter order, who take half. The cost is paid once and damage is rolled once. Without `save`,
one success roll is compared against each target's AC (or `dc`). With `save: dex`, every target
rolls a saving throw against `dc` (default 12) and takes half on a success. Bystanders of the
encounter (passive NPCs) are hit too and then join the fight, together with their combat group;
`spare_passive: yes` leaves them out.

```text
[Protagonist] Mara Voss
  [Ability: FIREBALL] Fireball
  kind: ATTACK
  category: MAGIC
  cost: mana 12
  dc: 13
  damage: 3d6
  area: all
  save: dex
```

### `[Talent: ID] Name` (inside the Protagonist)
Non-combat talents such as *Mind Reading* or an absurd *Gossip Attack*. The player uses them from the Talents menu, the right-click menu of an NPC or item, or by typing `use <talent>` / `cast <talent> on <target>`. The block's text is the description.
`target` (`none`, `npc`, `item`, `any`; default none), `cost` (`mana 10` / `stamina 5`), `uses` (uses per adventure; default unlimited), `gm` (instruction for the Game Master on what the talent reveals or causes), `locked`, `unlock_item`, `unlock_scene`, `unlock_defeat`, `unlock_guard`, `unlock_text`, `on_use` (script, `talent` dict in scope) (+ `on_use_text`).

```text
[Protagonist] Mira
  [Talent: MIND_READING] Mind Reading
  Hear what a person really thinks for a moment.
  target: npc
  cost: mana 10
  uses: 3
  gm: Reveal the target's true thoughts in one italic sentence.
  on_use: tw.vars.set('minds_read', tw.vars.get('minds_read', 0) + 1)
```

Put the readable name after the bracket (`[Talent: MIND_READING] Mind Reading`); players type that name.

## Builder modes

- **Strict Adherence**: the AI keeps the blueprint's structure and the sequence order, and only adds entities that are needed to make it playable.
- **Creative Expansion**: the blueprint is the backbone. The AI may add sequences, scenes, NPCs and side content around it.

Fixed values are enforced in **both** modes.

## Example

```text
A salvage technician wakes up in the brig of a derelict ship drifting toward a star.
Tone: claustrophobic sci-fi. Twist: the ship's AI locked her up to protect her.

[World]
win: The reactor is shut down and Mara reaches the escape pod.
lose_guard: tw.vars.get('radiation', 0) >= 100

[Protagonist] Mara Voss
role: Salvage technician
hp: ~80
inventory: MULTITOOL

[Scene: CELL] Brig Cell
Rusted, cramped, lit only by an emergency lamp.
on_enter_text: The hatch slams shut behind you.

[Scene: CORRIDOR] ?

[Exit: CELL -> CORRIDOR] a jammed bulkhead door
code: 4711
on_unlock: |
  tw.vars.set('alarm', True)
  tw.story.narrate("Klaxons start howling deep inside the ship.")

[Readable: LOGBOOK] Torn Logbook
in: CELL
text: Day 212 - the bulkhead code is the year the ship was launched, 47-11.

[NPC: WARDEN] Unit 7 Security Drone
in: CORRIDOR
type: MONSTER
hp: 40
ac: 14
main_attack: Stun Prod | 1d6 | melee | dex
attack_when_holding: CORE_KEY
  [Ability: TASER] Taser Burst
  kind: ATTACK
  damage: 2d6

[Switch: BREAKER] Breaker Panel
in: CORRIDOR
states: OFF, ON
transition: OFF -> ON | item: FUSE | fail: Sparks fly. Something is missing.
outcome: ON -> flag: POWER_ON

[Sequence: 1] Break Out
Mara has to get out of the cell. The logbook holds the door code.
goal_scene: CORRIDOR
xp: 150
  [Rule: TALK_DRONE] Mara convinces @WARDEN over the intercom to open the door.
  script: tw.exits.unlock('CELL', 'CORRIDOR')
  max: 1

[Sequence: 2] Into the Reactor
The AI fills in this chapter's scenes, puzzles and exits.
goal_item: CORE_KEY

[Script: RADIATION_TICK] Radiation rises
trigger: on_turn_end
code: |
  if tw.scene.id.startswith('REACTOR'):
      tw.vars.set('radiation', tw.vars.get('radiation', 0) + 10)
```

Here `CORE_KEY`, `FUSE` and `MULTITOOL` are referenced but not declared, so the World-Builder is told to create them with exactly these IDs.
