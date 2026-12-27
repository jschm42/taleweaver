# Game Master Context Scoping

Status (2026-12-16): **implemented.** Agent rule: `.claude/rules/gm-context.md`.

## Problem

Until this change, every player message sent the whole adventure frame to both turn passes: the
full story text (`original_prompt`, or the GM summary condensed from it) as `WORLD CONTEXT`, the
whole `plot` with every later twist, all open quests and unearned awards of every chapter, and
the rule-locked containers and exits of the entire world. That cost tokens on every call, let the
Game Master foreshadow or leak later twists, and used a story text the author may have changed
after generation.

## Principle

The Game Master only learns what the **current chapter, region and scene** need. The story text
is informational only and never reaches a turn prompt; the plot is the author's overview and
never reaches it either.

| Scope | GM context | Source |
| --- | --- | --- |
| Adventure | ADVENTURE PREMISE: world, era, tone, starting situation and goal, stakes, characters known from the start; no twists | `AdventureTemplate.premise` |
| Adventure | ADVENTURE RULES, GAME OVER condition, content rules, narrator persona | unchanged |
| Finished chapters | STORY SO FAR: `- <title>: <on_end_sequence_text>` (200 chars) of the chapters before the active one; linear progression only (dynamic progression has no order) | `sequences` |
| Active chapter | CURRENT CHAPTER: title, `description` (player-facing), CHAPTER GM BRIEF (secret); walkthrough, goal, soft rules, sequence scripts as before. Nothing while no chapter is active (dynamic progression between chapters, or after `tw.sequences.clear()`) | `sequences[].gm_brief` (new) |
| Quests, awards | adventure-wide entries plus those of the active chapter; in linear progression also those of earlier chapters | `quests[].sequence_id`, `awards[].sequence_id` (new) |
| Region | `Region:` line (unchanged); SOFT UNLOCK RULES of the current region (was: adventure-wide); chat-mode scene list of the region plus the current scene's exit targets | `WorldScene.section_id` |
| Scene | location, present NPCs, objects, exits, hidden entities, memories, relations | unchanged |
| NPC routines | NPC ROUTINES (Pass 2): activity of present NPCs; usual place of absent ones only when the message names them or a present NPC has a relation to them, max. 5 | NPC `metadata_json.routine` |

A scene without a region (runtime dynamic scenes) has no region limit. An adventure with one
region sees the whole world, as before.

## Fields

- `AdventureTemplate.premise` (Text, max 2000 chars in the API; migration `d3a8f6c1e2b4`, which
  also drops `gm_summary` / `use_gm_summary`). Exported in the manifest's `adventure` block
  (format 1.6.0 readers ignore it). The World-Builder writes it (schema field `premise`, max
  ~1200 chars); imports of files without one draft it once with the small model from the plot
  and the chapter titles (`engine/adventures/premise.py`, never from the story text); the editor
  drafts it on request (`POST /{template_id}/generate-premise`, nothing stored). A manifest
  re-apply without a premise keeps the stored one. Adventures without a premise fall back to the
  plot (validator warning `premise_missing`).
- `sequences[].gm_brief`: secret Game Master notes for that chapter only. Blueprint `[Sequence]`
  keys `gm_brief`, `brief`, `gm`, `secret`, `secrets`, `gm_notes`.
- `quests[].sequence_id`, `awards[].sequence_id`: the chapter the entry belongs to; empty =
  adventure-wide; an unknown id is treated as adventure-wide (validator errors
  `quest_chapter_missing`, `award_chapter_missing`). Blueprint `[Sidequest]` / `[Award]` keys
  `chapter` / `sequence` take `2`, `SEQ_2` or a chapter id; numbered references are pointed at
  the generated chapter with that `order` after the merge (`blueprint/chapter_refs.py`).

`{hero}` / `{hero_role}` placeholders in the premise and the chapter texts are filled from the
session hero when the prompt is built.

## Code

| Piece | Where |
| --- | --- |
| Static prompt texts | `engine/turn/gm_context.build_gm_static_context` -> `MemoryManager.build_static_prompt` (`prompts.GAME_MASTER_SYSTEM_PROMPT_TEMPLATE`) |
| Chapter scope of quests / awards | `gm_context.chapter_scoped` in `turn_helpers.TurnProgressionBuilder` |
| Region scope | `gm_context.region_scene_ids`, `region_scenes`; `engine/turn/unlock_rules_prompt.py` |
| Token budget | `prompt_token_budget.static_prompt_fields` (blocks `premise`, `story_so_far`, `chapter`) |
| Validators | `core/world_validation/gm_context.py` |
| Editor | Overview -> Story: premise with "Draft from plot", plot marked as author overview (the story text is not shown in the editor); chapter form "GM brief (secret)"; quest and award dialogs "Chapter" |
| Tests | `tests/test_gm_context.py` (incl. an end-to-end check that story text, plot and other chapters' briefs never reach either pass), `tests/test_gm_context_authoring.py`, `tests/test_premise.py` |
