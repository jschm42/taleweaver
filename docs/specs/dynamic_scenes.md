# Dynamic Scenes and Zones

Status: implemented (manifest format 1.4.0). This document describes the design as built.

Authoring syntax: [world-builder-syntax.md](../world-builder-syntax.md) (dynamic scenes, dynamic
exits, NPCs and items placed in a zone). Field reference:
[adventure_format.md](adventure_format.md) (`dynamic_generation`, scene and exit `dynamic_zone`).
Scripting API: [scripting_engine.md](../scripting_engine.md) (`tw.scene.teleport_dynamic`,
`generated_scene`).

Dynamic scenes let an adventure grow beyond its authored scene graph while it is played.
The base adventure never changes: everything that is generated lives in the session.

---

## 1. Concepts

| Term | Meaning |
| --- | --- |
| **Dynamic exit** | An exit with a `dynamic_zone` block. Its target is a deterministic placeholder id (`DYN_*` pseudo-name, `engine/world/dynamic_pseudoname.py`) that does not exist until the player walks through. |
| **Pre-mapped dynamic scene** | An authored scene with a `dynamic_zone` block (`[DynamicScene]`). Its authored exits and static entities stay; description, visuals, audio and procedural entities are generated on first entry. |
| **Zone** | All dynamic scenes that share a `zone_id`. The zone config holds theme, `max_depth` (1-10), `danger_level`, caps, spawn chances, instructions and the optional `on_after_generated_script`. |
| **Cluster** | One playthrough of a zone: the rooms the player can reach from the entry exit, up to `max_depth`. With `cul_de_sac_on_max_depth` (default on) the deepest room is a dead end with the climax. |
| **Cluster blueprint** | A small in-game adventure planned once when the player enters the zone: title, story arc, climax goal, key item, antagonist, rooms (nodes) and passages (edges). Stored per zone in `entity_states["__dynamic_clusters__"]`. |
| **Room plan** | The rolled number and kind of NPCs and objects for one room, from caps, spawn chances, the room's role and placed entities. |

Adventure-wide defaults live in `AdventureTemplate.dynamic_generation` (image and audio modes,
LLM tier `mechanics` / `narration` / `world_builder`, `max_npcs`, per-type caps, spawn chances,
interlude quotes). A zone can override most of them (`resolve_effective_dynamic_rules`).
Schemas and normalization: `engine/world/dynamic_scene_schemas.py`.

## 2. Runtime flow

There are three entry points: the player traverses an exit (`turn_interactions` →
`dynamic_scene_flow.prepare_dynamic_traversal_sse`, which streams status events), the GM moves
the player through a dynamic exit (`turn_state_applier`), or a script teleports
(`dynamic_teleport`, section 3). Static targets and rooms that are already generated are left
alone (traversal only syncs the scene audio). Otherwise `materialize_dynamic_scene_for_exit`
runs:

1. **Interlude quote** (optional): a HUMANOID or BEING NPC the player knows says a short line in
   its cast TTS voice while the room is generated (`dynamic_interlude_candidates.py`,
   `engine/world/dynamic_interlude_quote.py`).
2. **Cluster blueprint**: on the first room of a cluster, `dynamic_cluster_graph.ensure_cluster_blueprint`
   asks the architect (`engine/world/dynamic_cluster_architect.py`) for a blueprint, normalizes it
   against the canonical skeleton (`build_canonical_cluster_skeleton`: depth 1 entry, a branch at
   depth 2, converging at depth 3, a chain to `max_depth`; roles `entry`, `obstacle`, `branch`,
   `climax`) and falls back to a deterministic blueprint when the LLM fails. Each room's session
   `dynamic_zone` then carries its own `theme` and `instructions`
   (`dynamic_cluster_node_zone.py`); the author's values stay in `root_theme` /
   `root_instructions` / `root_instructions_scope`.
3. **Room plan and prompt**: `dynamic_scene_plan.roll_scene_plan` rolls the room's content;
   `dynamic_scene_prompt.build_scene_prompts` adds the instructions for this depth
   (`instructions_scope`: `once`, `first_scene`, `max_depth`, `all_scenes`), the cluster context
   (`cluster_consistency`: global theme, root theme, rooms, NPCs and items generated so far,
   `dynamic_cluster_context.py`) and the placed entities that are due.
4. **Generation**: `dynamic_scene_generator.generate_dynamic_scene_payload` makes one structured
   call (`DynamicGeneratedScenePayload`) with the zone's LLM tier. Without a configured provider
   or on failure, `dynamic_scene_fallback.py` builds a deterministic room that still contains the
   placed entities.
5. **Enforcement**: `apply_scene_plan_to_payload` cuts the payload to the plan (peaceful zones
   lose hostile NPCs); placed entities are protected from every cut (`dynamic_required_entities.py`).
6. **Challenges** (`dynamic_challenge_helper.py`): hostile NPC HP is scaled against the party
   (protagonist max HP plus the active companion, 40-400) by combat role and danger level;
   weapons, consumables and wearables get balanced stats; puzzle scripts are sanitized and lock
   references wired. Below the climax a zone key is placed on an enemy; at the climax a boss is
   promoted and a locked chest added (skipped in peaceful zones).
7. **Persistence**: the room becomes a session `WorldScene` with its NPCs, objects and forward
   exits (`_persist_generated_scene_entities`); the not yet visited cluster nodes are stored as
   unmaterialized session scenes and exits (`persist_cluster_graph_from_entry`), so the map and
   later traversals see the planned graph.
8. **Media**: music starts at once; images are awaited or run in the background and are applied
   to the rows by `drain_pending_dynamic_visuals` after the arrival narration
   (`dynamic_scene_media.py`, image modes `off` / `inherit` / `simple` / `hq`).
9. **Hook**: `on_after_generated_script` runs with `generated_scene` / `tw.generated_scene`.

Pre-mapped dynamic scenes go through `materialize_existing_dynamic_scene` instead: the scene
row exists, keeps its authored exits and static entities, and only gets the generated parts.
`is_unmaterialized_dynamic_scene` decides whether a session scene still waits for generation.

Because every generated row belongs to the session, checkpoints and saves contain the
generated rooms like any other session world row.

## 3. Scripts and teleports

`tw.scene.teleport_dynamic(...)` records `ScriptChangeset.teleport_dynamic_request`;
`dynamic_teleport.apply_script_teleport` resolves it after the script: it reuses an existing
dynamic exit (by `zone_id`, exit id or placeholder id) or builds a virtual zone from the given
theme, materializes the room, optionally adds a return exit to the origin scene and moves the
protagonist. `fresh=True` generates a new room on every call. `tw.scene.teleport` to an
unmaterialized placeholder or pre-mapped dynamic scene materializes it first.

## 4. Authoring

* **Blueprint**: `[DynamicScene: ID]`, `[Exit]` with `dynamic_zone` keys, `[NPC]` / `[Item]` with
  `in: ZONE_ID` and `depth` (`engine/blueprint/zone_entities.py` writes them into
  `required_entities`), `[World]` `dynamic_*` keys.
* **Editor**: the Dynamic page (`components/editor/pages/DynamicPage.vue`,
  `DynamicGenerationSection.vue`) for the adventure defaults, `DynamicZoneFields.vue` on exits and
  scenes, **Placed NPCs & items** (`DynamicZoneEntitiesField.vue`).
* **Map**: placeholder targets keep their details hidden in the travel overlay until visited;
  regions skip dynamic scenes (they have no `section_id`).

## 5. Tests

`tests/test_dynamic_scenes.py`, `test_dynamic_challenges.py`, `test_dynamic_cluster_node_zone.py`,
`test_dynamic_items.py`, `test_dynamic_sequences.py`, `test_dynamic_zone_entities.py`.

## 6. Limits and open points

* Generated rooms exist only in the session that created them; there is no way to keep a good
  room in the base adventure.
* A cluster has at most 12 rooms and 16 passages (blueprint limits) and a depth of 10.
* The room logic lives in `backend/api/routes/adventures/dynamic_*.py`; moving it into
  `backend/engine/` would match the package layout in `.claude/rules/architecture.md`.
