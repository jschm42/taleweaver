# Feature modules

Status: foundation (issue #185). The modules' prompt and schema contributions follow with the
token-budget milestone (#186 to #188).

## What a feature module is

A switchable part of the engine: the rules, Pass 1 fields and state it adds to a turn. The
catalog lives in `backend/engine/features/catalog.py`:

| Id | Feature | Content that makes `auto` on |
| --- | --- | --- |
| `checks` | [Dice checks](dice_checks.md) the Game Master asks for (checks written by the author always roll) | rule mode rpg or story |
| `npc_memory` | NPC memory | an NPC with `memory_slots` above 0 |
| `npc_attitude` | [NPC attitude](dice_checks.md#4-attitude-and-reactions-backendengineattitudes) (rule mode rpg only) | an NPC with `attitude` |
| `npc_conversations` | NPC conversations | the `npc_conversations` switch, or NPCs with relations or topics |
| `cutscenes` | Cut-scenes | at least one cut-scene |
| `fast_travel` | Fast travel | a scene with `is_fast_travel_point` |
| `audio` | Audio | at least one audio track |
| `clock` | Clock & time | `clock_enabled` is true |
| `npc_routines` | [NPC daily routines](npc_routines.md) (needs the clock) | an NPC with a `routine` |
| `exit_access` | [Opening hours](exit_opening_hours.md) (hours need the clock, "NPC present" does not) | an exit with `access` |
| `scene_variants` | [Day and night images](scene_image_variants.md) (the time of day needs the clock) | a scene with `image_variants` |
| `item_action_guards` | Item action guards (allow or block `equip`, `unequip`, `use`, `pickup`, `drop`, `transfer` by condition) | any non-`CONSTRUCTABLE` item with `action_guards` |
| `item_resources` | Item resources (charges, ammunition, fuel, durability pools and `on_depleted` hooks) | any non-`CONSTRUCTABLE` item with `resource` |
| `item_stacks` | [Item stacks](item_stacks.md) (one item with a quantity, spread over places, `on_stack_*` hooks) | an item with `stack` |

## Switch states

Stored in the adventure column `features` as `{"<id>": "on" | "off"}`:

* `auto` (default, not stored): on as soon as the adventure has content for the feature.
* `on`: on even without content.
* `off`: off even with content.

Adventures without a stored value keep their behaviour. Unknown ids and states are dropped.
The validator warns with `feature_off_has_content` when a switched-off feature still has
content. The manifest carries the switches as `features` (only non-auto values), so exports,
imports and clones keep them.

## Where the switches are used

`backend/engine/features/settings.py`: `feature_enabled(raw, id, has_content)` and
`resolve_features(raw, flags)`. `backend/engine/features/content.py` computes the content
flags from plain dicts, so the validator and the runtime share the same detection.

Wired into the turn pipeline:

* **Pass 1 schema (#186):** a module lists the Pass 1 fields it adds (`pass1_fields`). While it
  does not apply, those fields are left out of the `MechanicsIntent` schema
  (`llm_intents.mechanics_intent_for`, cached per set of disabled fields). Today only NPC
  memory has Pass 1 fields (`npc_memories`).
* **NPC memory:** when the module does not apply, the NPC MEMORY blocks of both passes are
  left out as well, so the prompt never asks for fields the schema no longer has.

## Editor page

"Features & token budget" (Logic group of the adventure editor, `components/editor/pages/FeaturesPage.vue`)
lists every module with a switch (Auto / On / Off), whether the adventure has its content and
whether the module applies now. Switches are part of the adventure form and go through the
editor's save bar (`PATCH /api/adventures/{id}`, field `features`; `normalize_features` drops
`auto`, so an all-auto adventure stores `null`). The module overview comes from
`GET /api/adventures/{template_id}/editor/features` (`feature_routes.py`, `engine/features/overview.py`).
The pure switch rules are in `components/editor/features/featureSwitches.ts` (tested in
`frontend/tests/featureSwitches.test.mjs`).

Token estimate (same page): `POST /api/adventures/{template_id}/editor/features/estimate` with the
draft `features` returns the Pass 1 / Pass 2 totals and the blocks, measured on the user's latest
session of the adventure (`backend/engine/features/token_estimate.py`, the same measurement as
`scripts/prompt_token_budget.py`). A session plays on its own copy of the adventure taken at its
start, so the draft replaces the switches of that copy in memory and the transaction is rolled
back: nothing is stored. Saved switches reach only sessions started after saving. The page lists the
largest blocks and sums up the rest, and marks a shown estimate as outdated once the switches
differ from the measured ones. Without a session of the user the answer is `available: false`: the
estimate needs a started adventure (starting a session writes files, so no sandbox session is used).

* **Rule texts & legacy switches (#187):** `backend/engine/features/rules.py` exposes
  read-through helpers for the existing switches (`clock_enabled`, `fast_travel_enabled`,
  `audio_enabled`, `npc_conversations`, `rule_enforcement_mode`) without changing stored values.
  `compose_mechanics_suffix` and `compose_narration_formatting` drop fragments of disabled
  modules (`clock`, `npc_memory`, `npc_conversations`) while staying byte-identical when every
  module is active.
