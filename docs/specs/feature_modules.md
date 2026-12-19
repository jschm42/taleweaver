# Feature modules

Status: foundation (issue #185). The modules' prompt and schema contributions follow with the
token-budget milestone (#186 to #188).

## What a feature module is

A switchable part of the engine: the rules, Pass 1 fields and state it adds to a turn. The
catalog lives in `backend/engine/features/catalog.py`:

| Id | Feature | Content that makes `auto` on |
| --- | --- | --- |
| `npc_memory` | NPC memory | an NPC with `memory_slots` above 0 |
| `npc_conversations` | NPC conversations | the `npc_conversations` switch, or NPCs with relations or topics |
| `cutscenes` | Cut-scenes | at least one cut-scene |
| `fast_travel` | Fast travel | a scene with `is_fast_travel_point` |
| `audio` | Audio | at least one audio track |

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

Not yet: the other existing switches read through the registry, the prompt fragments and the
rule texts (#187), and the editor page with token estimates (#188).
