# NPC Pool and Respawn

Status: implemented. Part 1: scripts (issue #376), part 2: pool NPCs (#377), part 3: scene spawners
(#378).

An open world needs NPCs that come back: wolves on the road every night, a thief who tries
again tomorrow, a pack that fills up after it was beaten. Without support an author hides and
reveals single NPCs in a script that runs with every message, and a defeated one stays
defeated.

Scripting API: [scripting_engine.md](../scripting_engine.md#twnpcs).

## Decisions

| Question | Decision |
| --- | --- |
| How are times measured? | In elapsed ticks. Spans are read by the adventure's time system, so `"1d"` and `"2u"` (two hourglasses) both work, also while the clock display is off. |
| When does the waiting time start? | With the defeat or despawn, not with the call. A script may ask for the same return with every message. |
| Who carries out a scheduled return? | The engine, no script timer needed. |
| Does a defeated NPC get up in front of the player? | No. It waits until the player has left the scene (or a rest has passed). |
| The NPC is due in the player's scene, but is not lying there? | It comes in with the next narration, which gets a one-time reminder. |
| Where does it return? | Where the script says, else where it went down. An NPC with a daily routine returns to its routine. |
| What does it bring? | Full HP, no status effects, no memory of the fight's outcome in the rules. It keeps what it still carries; loot is not created again. |
| Do copies pile up? | No. `spawn` reuses a despawned copy as a new character: memory, attitude and routine record start over. |

## Data

`entity_states["__npc_pool__"]`, part of every checkpoint:

* `down`: `{ID: {at, scene_id}}`, when and where an NPC was defeated or despawned. The engine
  notes every defeat, whatever caused it.
* `pending`: `{ID: {due, scene_id, position}}`, scheduled returns.
* `spawned_at`: `{ORIGINAL_ID: tick}`, for spawn cooldowns.
* `scene`: the last narrated scene, to tell an arrival from staying.

A despawned NPC is in the scene `__DESTROYED__`, like a destroyed item, and hidden.

## Pool NPCs

An NPC with `metadata_json.is_template` (only `true` is stored) is a **pool NPC**: it never
appears itself, only copies of it do. `engine/rules/pool_npc.py` holds the rules:

* A new session (and a region built later) gets its row in the scene `__DESTROYED__`, hidden
  (`session_placement` in `session_cloning.clone_entity`). So it is no target, needs no special
  case in the prompts, and is there as the source of copies.
* `tw.npcs.spawn` and `clone` drop the flag from the copy. `clone` without a scene puts the copy
  into the protagonist's scene, because the pool NPC has none. `respawn` refuses a pool NPC.
* It gets no routine place, no start attitude and no place in the party. Its copies follow the
  routine and have the attitude of the template.
* In the editor it keeps a scene: that is where it belongs, and with which region it reaches a
  running session. Characters page: section *NPC pool*; form: toggle *Pool NPC* (Visibility).
* Blueprint `pool: yes`, World-Builder field `is_template`, patch field `is_template` for the
  assistant and the AI fixes.
* Validator: `pool_npc_never_spawned` (no spawner and no script names it), `pool_npc_expected` (a goal needs its
  defeat, an exit its presence, or it should start in the party). A combat group with one pool
  NPC is no finding.

## Scene spawners

`WorldScene.spawners` (JSON, at most 6 per scene, rules in `engine/rules/spawners.py`) keeps a
place filled without a script:

| Field | Meaning |
| --- | --- |
| `id` | Unique in the scene; made from `npc_id` when missing |
| `npc_id` | Whose copies appear, normally a pool NPC |
| `count` | Most copies at the same time (1-10, default 1) |
| `position` | Place within the scene |
| `open_hours`, `days` | When they are there, same form as [exit opening hours](exit_opening_hours.md); missing = always |
| `guard_expression` | Python condition; while it is False, the copies are gone |
| `respawn_after` | Time from a defeat until the copy is replaced (`"8h"`, `"1d"`, `"2u"`); missing = never |

* `engine/turn/spawner_flow.py` runs inside the two passes of the pool flow. Before the narration
  it looks at the player's scene: on arrival the scene is simply populated, while the player stays
  copies come and go with a one-time reminder. With the time events it brings all other scenes
  up to date.
* A copy carries `entity_states[<copy>]["spawner"]` = `<scene>:<spawner id>`. It fills its place
  while it lives (also elsewhere), and while it is down until `respawn_after` has passed. A copy
  that is despawned by a script counts like a defeated one.
* When hours or guard end, living copies leave; the defeated stay. The next time the copies are
  new characters with full HP (the rows are reused). The active companion is never sent away.
* Without a clock that has a time of day, hours never close a spawner (warning
  `spawner_hours_without_clock`). Worlds that count units (hourglasses) use the guard for the time
  of day; `respawn_after` works in every time system.
* Feature module `npc_spawners`. Blueprint key `spawn:` on `[Scene]`, World-Builder field
  `spawners`, patch field `spawners`. Editor: scene page, *Advanced*, *Spawners*.
* Validator: `spawner_unknown_npc`, `spawner_invalid_guard`, `spawner_invalid_respawn` (errors),
  `spawner_regular_npc`, `spawner_hours_without_clock`, `spawner_days_without_date` (warnings).

## Flow

* `engine/scripting/npc_spawn.py`: `tw.npcs.spawn`, `spawned`, `despawn`, `respawn`,
  `cancel_respawn`. They record `ScriptChangeset.npc_pool_ops`; every changeset applier replays
  them with `npc_pool.apply_npc_pool_ops` before it applies entity updates, because a returning
  NPC first loses its past fight and then gets its new values.
* `engine/turn/npc_pool_flow.py`: `prepare_npc_pool` before the narration (next to
  `prepare_routines`), `settle_npc_pool` with the time events (after the narration tick, travel,
  rest, debug and script clock changes).
* Nothing returns during a fight or while a choice is open. The due time is kept, so the return
  is caught up.
* Copies made by the init script are added together with the session's world
  (`script_item_apply.insert_clone_rows`).
