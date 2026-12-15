# Roadmap

This roadmap plans the features from [discussion #172](https://github.com/jschm42/taleweaver/discussions/172) (open-world ideas). Each feature is an issue, and each phase is a milestone. Dates are estimates. They assume the current work (staged world generation phase A, stricter CI) lands first.

**Rule for every new feature:** once Phase T is done, each feature is built as a module in the feature registry ([#185](https://github.com/jschm42/taleweaver/issues/185)). That means its own schema fields, prompt blocks, an auto-off condition and a token estimate, so adventures that do not use it pay no tokens for it.

## Order

```mermaid
flowchart TD
    T["Phase T: Token budget and feature modules<br/>Jan to Feb 2027"] --> Q["Phase 0: Quick wins<br/>Mar 2027"]
    Q --> R["Phase 1: Living day<br/>Mar to Apr 2027"]
    R --> E["Phase 2: Economy<br/>May to Jul 2027"]
    E --> C["Phase 4: Clothing<br/>Aug to Sep 2027"]
    S["Phase 3: Sites<br/>from May 2027, independent"]
```

## Phase T: Token budget and feature modules

[Milestone](https://github.com/jschm42/taleweaver/milestone/1) · Jan to Feb 2027 · comes before all other features.

| Issue | Feature |
| --- | --- |
| [#181](https://github.com/jschm42/taleweaver/issues/181) | Condense the story text into a GM summary (first step) |
| [#182](https://github.com/jschm42/taleweaver/issues/182) | Measure token use per prompt block |
| [#183](https://github.com/jschm42/taleweaver/issues/183) | Slimmer character sheet in the prompts |
| [#184](https://github.com/jschm42/taleweaver/issues/184) | Cap scene decorations in the Pass 2 context |
| [#185](https://github.com/jschm42/taleweaver/issues/185) | Feature registry (auto / on / off) |
| [#186](https://github.com/jschm42/taleweaver/issues/186) | Per-adventure Pass 1 schema |
| [#187](https://github.com/jschm42/taleweaver/issues/187) | Rule texts from module fragments; existing switches become modules |
| [#188](https://github.com/jschm42/taleweaver/issues/188) | Editor page "Features & token budget" |

Gate: the registry is in place, and every new feature is built as a module.

## Phase 0: Quick wins

[Milestone](https://github.com/jschm42/taleweaver/milestone/2) · Mar 2027.

| Issue | Feature |
| --- | --- |
| [#189](https://github.com/jschm42/taleweaver/issues/189) | NPC usual scenes next to allowed scenes |
| [#190](https://github.com/jschm42/taleweaver/issues/190) | NPC appearance limit 300 characters |
| [#191](https://github.com/jschm42/taleweaver/issues/191) | Validator warning without age rating and content warnings |

Already done: empty send triggers `/listen`, and the full NPC portrait on Shift ([#174](https://github.com/jschm42/taleweaver/pull/174)).

## Phase 1: Living day

[Milestone](https://github.com/jschm42/taleweaver/milestone/3) · Mar to Apr 2027.

| Issue | Feature |
| --- | --- |
| [#192](https://github.com/jschm42/taleweaver/issues/192) | NPC daily routines: spec and engine core |
| [#193](https://github.com/jschm42/taleweaver/issues/193) | NPC daily routines: script API, editor and generation |
| [#194](https://github.com/jschm42/taleweaver/issues/194) | Validator warning: routines without the clock |
| [#195](https://github.com/jschm42/taleweaver/issues/195) | Exit opening hours and "NPC present" access |
| [#196](https://github.com/jschm42/taleweaver/issues/196) | Day and night variants of scene images (opt-in) |

Gate: spec `docs/specs/npc_routines.md` accepted.

## Phase 2: Economy

[Milestone](https://github.com/jschm42/taleweaver/milestone/4) · May to Jul 2027 · rule modes rpg and story, not chat.

| Issue | Feature |
| --- | --- |
| [#197](https://github.com/jschm42/taleweaver/issues/197) | Currency, wallet and money guardrail |
| [#198](https://github.com/jschm42/taleweaver/issues/198) | Money script API, quest rewards and debt game over |
| [#199](https://github.com/jschm42/taleweaver/issues/199) | Shops: stock, buy and sell dialog |

Gate: economy spec and balancing concept.

## Phase 3: Sites

[Milestone](https://github.com/jschm42/taleweaver/milestone/5) · from May 2027 · independent, can run in parallel.

| Issue | Feature |
| --- | --- |
| [#200](https://github.com/jschm42/taleweaver/issues/200) | Sites: a level below regions with shared context |
| [#201](https://github.com/jschm42/taleweaver/issues/201) | Duplicate and export sites |

## Phase 4: Clothing

[Milestone](https://github.com/jschm42/taleweaver/milestone/6) · Aug to Sep 2027.

| Issue | Feature |
| --- | --- |
| [#202](https://github.com/jschm42/taleweaver/issues/202) | Equipment slots for NPCs and a base layer slot |
| [#203](https://github.com/jschm42/taleweaver/issues/203) | Clothing in the prompt and noticeable changes |
| [#204](https://github.com/jschm42/taleweaver/issues/204) | NPCs change their outfit |
| [#205](https://github.com/jschm42/taleweaver/issues/205) | Appearance without clothing in the image prompt |

Gate: clothing spec, and the validator warns about a missing age rating ([#191](https://github.com/jschm42/taleweaver/issues/191)).

## For every phase

- A spec under `docs/specs/` before the code.
- One manifest format bump per phase that adds fields, with export, import, cloner, `.adz` and session snapshot.
- New commands go into the Play-Agent prompt, the MCP server and `twScriptApiDefinitions.ts`.
- World-Builder schema and blueprint keys, so generated worlds can use the features.
- A small test adventure in the Test-Lab per phase.

## Working on an issue

Comment "I'll take this" on an issue. An issue without an assignee is free. Close it from the PR with `Closes #<number>`.
