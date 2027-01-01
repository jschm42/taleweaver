# NPC Pool and Respawn

Status: part 1 (scripts, issue #376) implemented; part 2 (pool NPCs, #377) and part 3 (scene
spawners, #378) planned.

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
