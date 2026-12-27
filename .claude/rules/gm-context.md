---
description: Game Master context scoping - the GM gets the premise, the active chapter (with its GM brief), the region and the scene; never the story text (original_prompt), the whole plot or later chapters.
trigger: model_decision
paths:
  - "backend/engine/turn/**/*.py"
  - "backend/engine/sessions/memory_manager.py"
  - "backend/engine/agent/**/*.py"
  - "backend/core/prompts.py"
---

# Game Master Context Scoping

The Game Master (Pass 1 and Pass 2) only learns what the **current chapter, region and scene**
need. Spec: [docs/specs/gm_context.md](../../docs/specs/gm_context.md). Code:
`backend/engine/turn/gm_context.py`, `backend/engine/turn/unlock_rules_prompt.py`.

## What the GM gets

| Scope | Content |
| --- | --- |
| Adventure | `premise` (setting frame, no twists), `rules`, `gameover_condition`, content rules, narrator persona |
| Finished chapters | STORY SO FAR: title + `on_end_sequence_text` (linear progression only) |
| Active chapter | `title`, `description`, secret `gm_brief`, `walkthrough`, `end_condition`, `soft_rules`, sequence scripts |
| Quests / awards | adventure-wide ones plus those whose `sequence_id` is the active chapter (linear: or an earlier one) |
| Region | `Region:` line, rule-locked containers and exits of the region, chat-mode scene list (region + exit targets) |
| Scene | location, present NPCs, objects, exits, hidden entities, NPC memory / relations, world memories |
| NPC routines | what present NPCs do now; the usual place of absent NPCs only when the message names them or a present NPC is related to them (max. 5) |

## Never

1. **Never send `original_prompt` (story text) to any GM / turn prompt.** It is informational
   only and may be outdated: the author edits the adventure after generation. Never derive GM
   text from it at play time, and never generate stored GM fields from it either.
2. **Never send the whole `plot`.** It is the author's overview with every later twist. The only
   exception is the legacy fallback in `gm_context.premise_text` for adventures without a premise.
3. Never put facts of later chapters into the prompt: no future `gm_brief`, `walkthrough`,
   `description` or chapter-bound quests/awards. A later twist belongs in the `gm_brief` of the
   chapter where it may come out.
4. Never list world-wide data (all scenes, all NPCs, all locks) when the region or scene
   suffices.

## When you add GM context

- New adventure-wide text: ask whether it can spoil a later chapter. If yes, it is a chapter
  field, not an adventure field.
- New per-chapter data: read it from `find_active_sequence` (or `build_gm_static_context`),
  never from all `sequences`.
- New quest/award-like lists: filter with `gm_context.chapter_scoped`.
- New world lists: limit with `gm_context.region_scene_ids` / `region_scenes`.
- Fill `{hero}` placeholders with `hero_from_state(state.entity_states)`.
- Keep `prompt_token_budget.static_prompt_fields` in step (it reuses `build_gm_static_context`)
  and extend `tests/test_gm_context.py`, whose end-to-end test asserts that story text, plot
  and other chapters' briefs never appear in either pass.
