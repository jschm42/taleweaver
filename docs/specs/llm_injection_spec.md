# LLM Injection & Turn Pipeline Specification

This document specifies the exact structure of Large Language Model (LLM) prompts, context injection mechanisms, and the multi-pass execution pipeline used during TaleWeaver gameplay turns.

---

## 1. Multi-Pass Turn Pipeline Overview

Every player message runs through `GameTurnManager` (`backend/engine/turn/turn_manager.py`), with shared building blocks in `turn_pass_flow.py` (guardrail chain, turn clock) and `turn_prompt_layout.py` (message layout). The full engine-side description, including every guardrail and state block, is kept in `.claude/rules/architecture.md` (section 2); this document focuses on what the LLM sees.

```
Player Message
   │
   ▼
[Pass 1: Mechanics LLM, small model] ──► MechanicsIntent ──► GameEvent
   │
   ▼
[Dice Resolution] skill checks (requested_skill_checks) and attacks (requested_attacks)
   │
   ▼
[Pass 1.5: Rule Validation & Reversion] guardrail chain + soft rules, removals, handovers,
   │                                     quests/awards hard rules, reveals
   ├── valid updates applied to SessionState
   └── invalid updates reverted and recorded as rule_violations
   │
   ▼
[Scene or active sequence changed?] ── yes ──► on_turn_end → status ticks → on_turn_start
   │
   ▼
[Pass 2: Narration LLM, complex model] ──► streamed prose (+ TTS)
   │
   ▼
[Narration tick] in-game clock advances once per player message → due time events
   │
   ▼
[Post-message] checkpoints, telemetry, persistence
```

1. **Pass 1 (Mechanics Pass):** Evaluates the player's action against the current state and proposes structured state changes. The model answers with the trimmed schema `MechanicsIntent` (`rpg` / `story` mode) or `ChatProgressionIntent` (`chat` mode) from `backend/engine/interaction/llm_intents.py`; both are converted into a `GameEvent` afterwards. Its `narrative_description` is a short English draft.
2. **Dice Resolution:** Deterministic rolls (`roll_skill_check`, `roll_attack`); results are filled in by the backend, never by the model.
3. **Pass 1.5 (Rule Validation & Reversion):** Server-side authoritative validation of all proposed state mutations. Illegal changes are reverted to the pre-turn state and recorded as `rule_violations`.
4. **In-game turn boundary:** An in-game turn spans all messages within one scene and active sequence. Only when one of them changes (`turn_pass_flow.crossed_turn_boundary`) do `on_turn_end`, status-effect ticks and `on_turn_start` run.
5. **Pass 2 (Narration Pass):** Generates the narration in the player's language. With `rule_violations` present it narrates the failure instead of inventing success.
6. **Narration tick:** After Pass 2 the clock advances by `time_per_turn` minutes (once per non-empty player message), then due `on_time_reached` scripts and timers fire.

---

## 2. Prompt Layout and Caching

* **Static system prompts.** The system prompt of each pass only holds static content: persona, adventure frame, rules, formatting and voice direction. Providers can therefore serve it from the prompt cache across messages; Anthropic models get explicit `cache_control` breakpoints (`backend/core/llm_request_tuning.py`).
* **Volatile content in the latest user message.** Everything that changes per message goes into the newest user message: the CURRENT STATE block (time, location with `Region:` line, NPCs, character sheet, notes, memories, compressed history), quests and awards, the outcome, violations and reminders.
* **Pass 1 user message** (`build_pass1_user_prompt`): CURRENT STATE, extra blocks, the tail of the previous GM narration (at most 400 characters, only to resolve references such as "open it"), then `PLAYER ACTION:`.
* **Pass 2 user message** (`build_narration_turn_block`): CURRENT STATE plus a TURN RESOLUTION block with the draft narration, the pruned technical outcome JSON, `CRITICAL RULE VIOLATIONS / REVERTS` when present, `REMINDERS` (e.g. an OPEN CHOICE, a CONVERSATION BEAT) and the speaker restriction to NPCs present in the scene.
* **History.** Pass 2 history holds only player and GM messages of earlier messages, starting at the player action that led into the current scene (`_since_scene_entry`); system events are kept for the current message only, and `[DEBUG` lines are never sent.
* **Session cache routing.** `GameTurnManager.initialize()` binds the session id; `GameMasterLLM._apply_request_routing` adds a per-session key so all calls of a session reach the endpoint with the warm cache (OpenRouter `extra_body.session_id`, OpenAI `prompt_cache_key`).

---

## 3. Context Injection Components

Every message, `GameTurnManager` builds the CURRENT STATE block depending on the configured `rule_enforcement_mode` (`rpg`, `story` or `chat`).

### 3.1 Character Sheet (`sheet_json`)

| Attribute | Source | Injected in Modes | Description |
| :--- | :--- | :--- | :--- |
| `name` | `Avatar` | All Modes | Protagonist character name. |
| `role` | `Avatar` | All Modes | Character class or narrative role (e.g. `"Mage"`, `"Scout"`). |
| `description` | `Avatar` | All Modes | Physical appearance and backstory. |
| `character`, `goal` | `Avatar` | All Modes, Pass 2 only | The hero's personality and motivation. They color gestures, reactions and wording (`GM_PROTAGONIST_PERSONA_RULE`), never the player's decisions. |
| `hp` / `max_hp` | `Avatar` | RPG, Story | Current and maximum health points. |
| `stamina`, `mana` | `Avatar` | RPG | Secondary physical and magical resource pools. |
| `stats` | `Avatar` + Equipment | RPG | Core attributes: Strength, Dexterity, Intelligence, Wisdom, Charisma, Armor Class. |
| `equipment` | `Avatar` | RPG, Story | Equipped items mapped to body slots. |
| `inventory` | `Avatar` | RPG, Story | List of carried items, descriptions, and quantities. |
| `status_effects` | `Avatar` | RPG, Story | Active conditions (e.g. `"Poisoned"`, `"Blessed"`). |

Talents and special actions (inside `stats`) are compacted per pass, and empty fields are left out everywhere (`engine/rules/ability_prompt.py`). Pass 2 gets each name with a short description. Pass 1 gets names only, and full details (cost, uses, tags) in combat or when the player names the ability.

---

### 3.2 Location Context (`location_context`)

| Attribute | Source | Description |
| :--- | :--- | :--- |
| `NAME` | `WorldScene` | Label of the current location. |
| `ID` | `WorldScene` | Unique scene identifier. |
| `DESCRIPTION` | `WorldScene` | Sensory description of the current room/environment. |
| `PRESENT NPCs` | `WorldEntity` | NPCs currently located in the scene, including HP, resources, demeanor, and `spatial_position`. |
| `OTHER NPCs` | `WorldEntity` | NPCs located elsewhere in the world (for off-scene movement reference). |
| `OBJECTS` | `WorldEntity` | Interactable items, containers (and visible contents), and switches (with `switch_state`). |
| `AVAILABLE EXITS` | `WorldExit` | All exits connected to the scene with destinations, lock status, and lock clues. |

---

### 3.3 World & Narrative State

| Attribute | Source | Description |
| :--- | :--- | :--- |
| `world_context` | `AdventureTemplate` | Foundational lore, story premise, and atmospheric guidelines. |
| `plot` | `AdventureTemplate` | Core plot summary and story milestones. |
| `rules` | `AdventureTemplate` | Special world laws and universal constraints. |
| `walkthrough` | Active sequence (`AdventureTemplate.sequences`) | Mini-walkthrough of the current sequence: intended puzzle solutions and progression steps. |
| `tone` | `AdventureTemplate` | Selected tone instructions (e.g., vocabulary, grit, dark fantasy). |
| `CURRENT GAME TIME` | `SessionState` | In-game clock formatted as `Day X, HH:MM`. |
| `quests_json` | `SessionState` | All active and completed quests with completion criteria. |
| `awards_json` | `SessionState` | Available achievements and unlock conditions. |

Further blocks are added only when they apply:

| Block | Source | Passes |
| :--- | :--- | :--- |
| `NPC MEMORY` | `entity_states["__npc_memory__"]` for memory NPCs in the scene (`npc_memory_prompt_block`) | Pass 1 with keys, slots and write rules (strict mode only); Pass 2 only the facts |
| `NPC RELATIONS` | NPC `relations` of present related NPCs | Pass 2 |
| `COMPANION` | `entity_states["__party__"]` (`party_prompt.companion_prompt_block`) | Both |
| World memories | `SessionState.world_memories`, at most the 8 newest relevant entries (`world_memories_prompt_block`) | Both |
| Soft rules | `{id, condition}` of the active sequence's open soft rules | Pass 1 |
| GM time lock | `prompts.GM_TIME_LOCKED_NOTE` while `gm_time_control` is off or the clock is paused | Pass 1 |

---

## 4. Pass 1: Mechanics Evaluation

In Pass 1, the LLM operates as the **Logic & Rules Engine** (typically using a fast, instruction-focused model).

### Dynamic Item Generation Guardrail
- Spontaneous item generation is permanently disabled in Pass 1 prompts.
- The LLM may only transfer existing pre-defined items from the adventure library or NPC inventories into the player's inventory or scene.

### Output Structure (`MechanicsIntent` → `GameEvent`)
The LLM outputs structured JSON matching `MechanicsIntent`, which is `GameEvent` without the backend-filled result fields (`skill_check_results`, `attack_results`, `tool_results`), the adventure-generator tools and the database-resolved `scene_label` / `image_prompt`. The main fields:

| Field | Mechanical Effect |
| :--- | :--- |
| `hp_change`, `stamina_change`, `mana_change` | Numerical adjustments to player resource pools. |
| `new_inventory_items` | Items moved into the protagonist's inventory. |
| `new_status_effects` | Status conditions added to the character sheet. |
| `new_scene_id` | Navigation: changes protagonist's current location. |
| `requested_skill_checks` | One dice check with a fixed level (`stat`, `difficulty`, `reason`, `affects`, `help_id`, `check_id` of an authored check); a failure blocks the changes that depend on it ([dice checks](dice_checks.md)). |
| `updated_entities` | State/stat updates for scene NPCs and objects. |
| `moved_entities` | Repositions NPCs or objects across scenes. |
| `updated_exits` | Changes exit lock states (`is_locked: false`). |
| `completed_quest_ids` | Marks completed quest milestones. |
| `earned_award_keys` | Unlocks achievement keys for the player. |
| `removed_inventory_item_ids` | Items the player uses up or drops (checked by the removal guard). |
| `npc_reactions` | A clear provocation or favour towards a present NPC with an attitude; the engine rolls its reaction (`[{npc_id, kind, reason}]`). |
| `given_items` | Items handed to an NPC in free text (`[{item_id, npc_id}]`). |
| `discovered_entity_ids` | Hidden scene entities the action discovered. |
| `requested_attacks` | Attack rolls against a target's Armor Class. |
| `triggered_soft_rule_ids` | Soft rules of the active sequence the action fulfilled. |
| `combination_intent` | Crafting request for a `CONSTRUCTABLE` recipe. |
| `companion_order` | `wait` / `follow` order for the active companion. |
| `npc_memories` | Facts memory NPCs keep about the protagonist (`{npc_id, key, text}`). |
| `new_world_memories` | Entries for `SessionState.world_memories`. |
| `remember_notes`, `forget_notes`, `clear_notes` | Player notes on the character sheet. |
| `extra_time_minutes`, `time_override_minutes`, `start_datetime_override` | GM time requests; ignored while GM time control is off or the clock is paused, extra time capped by `max_time_per_turn`. |
| `game_over` / `game_completed` | Ends the session with a specific `status_note`. |

---

## 5. Pass 1.5: Server-Side Rule Validation & Reversion

Before generating the narrative in Pass 2, `GameTurnManager` validates all state mutations against authoritative database gates. The guardrail chain (`turn_pass_flow._GUARDRAIL_STEPS`) runs in this order: crafting (constructable combination), no dynamic item generation, container unlocks, exit unlocks, switch transitions, NPC movement, hidden entity reveal. Sequence soft rules run first, item handovers and inventory removals run inside the item checks, and quest and award hard rules are checked when the event is applied. The main gates:

1. **Exit Lock Validation:**
   - **Item-Gated Exits:** Checks that the required key item is in player inventory AND referenced in the turn message (language-agnostic intent check).
   - **Code-Gated Exits:** Verifies the required passcode/secret word was supplied.
   - If invalid: Reverts `is_locked` back to `true`, cancels `new_scene_id`, and adds a violation notice.
2. **Container Lock Validation:**
   - Evaluates required unlock codes, items, or keys for container entities.
   - If invalid: Reverts `is_locked` to `true`, blocks access to nested loot, and adds a violation notice.
3. **Switch State Validation:**
   - Validates prerequisites for state transitions on `SWITCH` entities.
   - If invalid: Reverts `switch_state` to its pre-turn state and adds a violation notice.
4. **Visibility & Target Guardrails:**
   - Inspect and search commands are blocked if target entities are off-scene and not within the player's or present NPCs' accessible inventories.
5. **Inventory Removal Validation:**
   - A proposed `removed_inventory_item_ids` entry is kept only if the item is in the player's inventory and the turn message refers to it (ID, name, or a synonym/translation confirmed by the small model).
   - Engine reaction turns (prompts starting with a tag such as `[ITEM_GIVEN]`) skip the small-model check, so the exact ID or name must appear.
   - If invalid: the removal is dropped silently (logged as a warning); the player keeps the item. Crafting ingredient removals are added after this check and are not affected.

---

## 6. Pass 2: Atmospheric Narration Generation

In Pass 2, the LLM acts as the **Storyteller & Game Master** (typically using a larger, creative model).

### Handling Rule Violations
- The violations are listed under `CRITICAL RULE VIOLATIONS / REVERTS` in the TURN RESOLUTION block.
- If `rule_violations` is non-empty, the system overrides `game_event.narrative_description` with the list of failed preconditions.
- Pass 2 is explicitly commanded to narrate the **failure** (e.g., door remaining locked, chest resisting attempts, lack of required tools) and provide atmospheric narrative feedback without breaking immersion.

### Vocal Tags for TTS
- Narration supports bracketed vocal directives (e.g. `[whispers]`, `[shouts]`, `(softly)`).
- The TTS engine strips these tags before speech synthesis while matching character dialogue to configured NPC voices.
