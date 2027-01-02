# Roadmap

This roadmap plans the features from [discussion #172](https://github.com/jschm42/taleweaver/discussions/172) (open-world ideas), character progression (Phase P), character chat (Phase C), dice checks (Phase W), easy installation (Phase E) and multiplayer (Phase M). Each feature is an issue, and each phase is a milestone. There are no dates: a phase is done when it is done. The order matters, and it assumes the current work (staged world generation phase A, stricter CI) lands first.

**Rule for every new feature:** once Phase T is done, each feature is built as a module in the feature registry ([#185](https://github.com/jschm42/taleweaver/issues/185)). That means its own schema fields, prompt blocks, an auto-off condition and a token estimate, so adventures that do not use it pay no tokens for it.

## Order

```mermaid
flowchart TD
    T["Phase T: Token budget and feature modules"] --> A["Phase A: AI assistant in the editor"]
    A --> Q["Phase 0: Quick wins"]
    Q --> R["Phase 1: Living day"]
    R --> IT["Phase 1b: Items"]
    IT --> NP["Phase 1c: NPC Pool & Respawn"]
    NP --> IM["Phase 1d: Input modes"]
    IM --> E["Phase 2: Economy"]
    E --> C["Phase 4: Clothing"]
    C --> P["Phase 5: Assistant in play"]
    S["Phase 3: Sites<br/>independent"]
    T --> PP["Phase P: Character progression<br/>parallel to A and 0"]
    CC["Phase C: Character chat<br/>independent"]
    W["Phase W: Dice checks<br/>independent"]
    EI["Phase E: Easy installation<br/>independent, later"]
    D["Debug dialog<br/>independent"]
    F["Fallback provider<br/>independent"]
    I["Adventure integrity<br/>independent"]
    U["Session update<br/>independent"]
    M["Phase M: Multiplayer<br/>after release 1.0"]
```

## Phase T: Token budget and feature modules

[Milestone](https://github.com/jschm42/taleweaver/milestone/1) · comes before all other features.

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

## Phase A: AI assistant in the editor

[Milestone](https://github.com/jschm42/taleweaver/milestone/7) · right after Phase T. It only touches the editor, not the turn pipeline.

A collapsible assistant column in every editor dialog. It knows the page and its content, can take in the whole adventure, answers questions, suggests prompts and proposes changes like the AI validator. It replaces the one-shot World-Builder drawer (Ctrl+K). Spec: [docs/specs/editor_assistant.md](docs/specs/editor_assistant.md).

| Issue | Feature |
| --- | --- |
| [#210](https://github.com/jschm42/taleweaver/issues/210) | Assistant column in every editor dialog (stage 1) |
| [#211](https://github.com/jschm42/taleweaver/issues/211) | Context levels with token estimate |
| [#212](https://github.com/jschm42/taleweaver/issues/212) | Context-dependent prompt suggestions |
| [#213](https://github.com/jschm42/taleweaver/issues/213) | Change proposals as AI-validator cards with undo |
| [#214](https://github.com/jschm42/taleweaver/issues/214) | Stage 2: create scenes, exits and quests (idea 6.1) |

Gate: the assistant (stages 1 and 2) is in use in the editor.

## Phase 0: Quick wins

[Milestone](https://github.com/jschm42/taleweaver/milestone/2).

| Issue | Feature |
| --- | --- |
| [#189](https://github.com/jschm42/taleweaver/issues/189) | NPC usual scenes next to allowed scenes |
| [#190](https://github.com/jschm42/taleweaver/issues/190) | NPC appearance limit 300 characters |
| [#191](https://github.com/jschm42/taleweaver/issues/191) | Validator warning without age rating and content warnings |
| [#215](https://github.com/jschm42/taleweaver/issues/215) | Furnish a room: generate scene decorations (idea 6.3) |
| [#216](https://github.com/jschm42/taleweaver/issues/216) | Item assignment: show the holder, give a copy (idea 6.4) |

Already done: empty send triggers `/listen`, and the full NPC portrait on Shift ([#174](https://github.com/jschm42/taleweaver/pull/174)).

## Phase 1: Living day

[Milestone](https://github.com/jschm42/taleweaver/milestone/3).

| Issue | Feature |
| --- | --- |
| [#192](https://github.com/jschm42/taleweaver/issues/192) | NPC daily routines: spec and engine core |
| [#193](https://github.com/jschm42/taleweaver/issues/193) | NPC daily routines: script API, editor and generation |
| [#194](https://github.com/jschm42/taleweaver/issues/194) | Validator warning: routines without the clock |
| [#195](https://github.com/jschm42/taleweaver/issues/195) | Exit opening hours and "NPC present" access |
| [#196](https://github.com/jschm42/taleweaver/issues/196) | Day and night variants of scene images (opt-in) |

Gate: spec `docs/specs/npc_routines.md` accepted.

## Phase 1b: Items

[Milestone](https://github.com/jschm42/taleweaver/milestone/13) · before the economy, because shops need item tags. Source: [discussion #242](https://github.com/jschm42/taleweaver/discussions/242).

| Issue | Feature |
| --- | --- |
| [#303](https://github.com/jschm42/taleweaver/issues/303) | Fix: switch configuration is lost on save and export (first step) |
| [#304](https://github.com/jschm42/taleweaver/issues/304) | Switch states on every item type, "Advanced properties" in the item editor |
| [#305](https://github.com/jschm42/taleweaver/issues/305) | Action guards: allow or block item actions by condition |
| [#306](https://github.com/jschm42/taleweaver/issues/306) | Item tags |
| [#307](https://github.com/jschm42/taleweaver/issues/307) | Item resources: charges, ammunition, fuel, durability |
| [#308](https://github.com/jschm42/taleweaver/issues/308) | Group identical items in the inventory display |
| [Spec](docs/specs/item_stacks.md) | Item stacks: one item with a quantity, spread over places |

Gate: action guards cover every path that moves or uses an item, including Game Master changes.

Not planned for now: item weight.

## Phase 1c: NPC Pool & Respawn

[Milestone](https://github.com/jschm42/taleweaver/milestone/15) · for open-world adventures like Alderford. Spec: [npc_pool.md](docs/specs/npc_pool.md).

| Issue | Feature |
| --- | --- |
| [#376](https://github.com/jschm42/taleweaver/issues/376) | Scripting API for spawn, respawn, despawn and cooldowns |
| [#377](https://github.com/jschm42/taleweaver/issues/377) | Template NPCs, editor NPC pool and World-Builder support |
| [#378](https://github.com/jschm42/taleweaver/issues/378) | Declarative scene spawners |

## Phase 1d: Input modes

[Milestone](https://github.com/jschm42/taleweaver/milestone/16) · after Phase 1c. The player chooses between commands, free text or both; commands skip the interpreter call (Pass 1). Spec: [`docs/specs/input_modes.md`](docs/specs/input_modes.md).

| Issue | Feature |
| --- | --- |
| [#383](https://github.com/jschm42/taleweaver/issues/383) | Command resolver: commands run without Pass 1 |
| [#384](https://github.com/jschm42/taleweaver/issues/384) | `/go`, `/travel` and `/unlock` for players |
| [#385](https://github.com/jschm42/taleweaver/issues/385) | Hand skipped actions to the next Pass 1 |
| [#386](https://github.com/jschm42/taleweaver/issues/386) | Choose hybrid, commands only or always interpret |
| [#387](https://github.com/jschm42/taleweaver/issues/387) | Show whether an adventure works with commands only |

Gate: the resolver (#383) and the mode setting (#386) ship in the same release. Already done: arrivals and the prologue without Pass 1, token usage per turn ([#288](https://github.com/jschm42/taleweaver/pull/288)).

## Phase 2: Economy

[Milestone](https://github.com/jschm42/taleweaver/milestone/4) · rule modes rpg and story, not chat.

| Issue | Feature |
| --- | --- |
| [#197](https://github.com/jschm42/taleweaver/issues/197) | Currency, wallet and money guardrail |
| [#198](https://github.com/jschm42/taleweaver/issues/198) | Money script API, quest rewards and debt game over |
| [#199](https://github.com/jschm42/taleweaver/issues/199) | Shops: stock, buy and sell dialog |

Gate: economy spec and balancing concept.

## Phase 3: Sites

[Milestone](https://github.com/jschm42/taleweaver/milestone/5) · independent, can run in parallel.

| Issue | Feature |
| --- | --- |
| [#200](https://github.com/jschm42/taleweaver/issues/200) | Sites: a level below regions with shared context |
| [#201](https://github.com/jschm42/taleweaver/issues/201) | Duplicate and export sites |

## Phase 4: Clothing

[Milestone](https://github.com/jschm42/taleweaver/milestone/6).

| Issue | Feature |
| --- | --- |
| [#202](https://github.com/jschm42/taleweaver/issues/202) | Equipment slots for NPCs and a base layer slot |
| [#203](https://github.com/jschm42/taleweaver/issues/203) | Clothing in the prompt and noticeable changes |
| [#204](https://github.com/jschm42/taleweaver/issues/204) | NPCs change their outfit |
| [#205](https://github.com/jschm42/taleweaver/issues/205) | Appearance without clothing in the image prompt |

Gate: clothing spec, and the validator warns about a missing age rating ([#191](https://github.com/jschm42/taleweaver/issues/191)).

## Phase 5: Assistant in play

[Milestone](https://github.com/jschm42/taleweaver/milestone/8).

| Issue | Feature |
| --- | --- |
| [#217](https://github.com/jschm42/taleweaver/issues/217) | 5a: debug mode, the author changes the adventure from a running session |
| [#218](https://github.com/jschm42/taleweaver/issues/218) | 5b: player sandbox, world edits only in the session (idea 6.2) |

Gate: the editor assistant is proven, and player world edits are a module each adventure switches on.

## Phase P: Character progression

[Milestone](https://github.com/jschm42/taleweaver/milestone/9) · after Phase T, in parallel to Phases A and 0. P1 has no dependency and can start at once. Rule mode rpg only, off by default. Spec: [`docs/specs/character_progression.md`](docs/specs/character_progression.md).

| Issue | Feature |
| --- | --- |
| [#228](https://github.com/jschm42/taleweaver/issues/228) | P1: central XP grant and earned XP |
| [#229](https://github.com/jschm42/taleweaver/issues/229) | P2: levels, stat points and level-up UI |
| [#230](https://github.com/jschm42/taleweaver/issues/230) | P3: attributes add damage in progression mode |
| [#231](https://github.com/jschm42/taleweaver/issues/231) | P4: enemy scaling by hero level |
| [#232](https://github.com/jschm42/taleweaver/issues/232) | P5: editor, World-Builder, scripting and Play-Agent |

Gate: a simulation test confirms the default curve (2 points per level, cap 20, 8 % enemy scaling). Skills come in a later stage.

## Phase C: Character chat

[Milestone](https://github.com/jschm42/taleweaver/milestone/12) · independent, can start at any time. A simple chat with 1 to 5 characters from "My characters", without an adventure. It does not touch the turn pipeline and is not a feature module. Spec: [`docs/specs/character_chat.md`](docs/specs/character_chat.md).

| Issue | Feature |
| --- | --- |
| [#298](https://github.com/jschm42/taleweaver/issues/298) | C1: saved chats, group replies and API |
| [#299](https://github.com/jschm42/taleweaver/issues/299) | C2: chat screen, new-chat dialog and skins |
| [#300](https://github.com/jschm42/taleweaver/issues/300) | C3: read aloud, play as a character, change the cast |

Gate: C1 and C2 ship together; C3 follows once the basic chat is in use.

## Phase W: Dice checks and NPC reactions

[Milestone](https://github.com/jschm42/taleweaver/milestone/14) · independent. Dice decide risky actions, risky answers in choice dialogs and how NPCs react. Rule mode rpg only. Spec: [`docs/specs/dice_checks.md`](docs/specs/dice_checks.md).

| Issue | Feature |
| --- | --- |
| [#339](https://github.com/jschm42/taleweaver/issues/339) | W1: checks decide what happens |
| [#340](https://github.com/jschm42/taleweaver/issues/340) | W2: checks on dialog answers |
| [#341](https://github.com/jschm42/taleweaver/issues/341) | W3: NPC attitude and reaction roll |
| [#342](https://github.com/jschm42/taleweaver/issues/342) | W4: conversation goals and checks on scenes, objects and exits |
| [#343](https://github.com/jschm42/taleweaver/issues/343) | W5: editor, validator, World-Builder and Play-Agent |

Gate: after W1, measure tokens per turn and how often Pass 1 asks for a check.

## Phase E: Easy installation

[Milestone](https://github.com/jschm42/taleweaver/milestone/17) · independent, planned for later. A Windows app with installer and updates, and ready-made Docker images, so that nobody needs a terminal, Git, Python or Node.js to play. Spec: [`docs/specs/easy_installation.md`](docs/specs/easy_installation.md).

| Issue | Feature |
| --- | --- |
| [#399](https://github.com/jschm42/taleweaver/issues/399) | E1: make the server ready for packaging |
| [#400](https://github.com/jschm42/taleweaver/issues/400) | E2: Windows desktop app with installer |
| [#401](https://github.com/jschm42/taleweaver/issues/401) | E3: desktop updates with a backup |
| [#402](https://github.com/jschm42/taleweaver/issues/402) | E4: sign the Windows app |
| [#403](https://github.com/jschm42/taleweaver/issues/403) | E5: prebuilt Docker images |

Gate: E3 works before the app is offered to everyone. E5 does not depend on the desktop app.

## Phase M: Multiplayer

[Milestone](https://github.com/jschm42/taleweaver/milestone/11) · **after release 1.0**. Up to four players share one adventure world on the same server. Everyone moves freely, and a group fights together when its members stand in the same scene. Spec: [`docs/specs/multiplayer.md`](docs/specs/multiplayer.md).

| Issue | Feature |
| --- | --- |
| [#277](https://github.com/jschm42/taleweaver/issues/277) | M1: split the session into shared world and player state |
| [#278](https://github.com/jschm42/taleweaver/issues/278) | M2: open a shared world, invite and join |
| [#279](https://github.com/jschm42/taleweaver/issues/279) | M3: live updates and presence |
| [#280](https://github.com/jschm42/taleweaver/issues/280) | M4: several heroes in one scene |
| [#281](https://github.com/jschm42/taleweaver/issues/281) | M5: independent turns in different scenes |
| [#282](https://github.com/jschm42/taleweaver/issues/282) | M6: groups |
| [#283](https://github.com/jschm42/taleweaver/issues/283) | M7: group combat |
| [#284](https://github.com/jschm42/taleweaver/issues/284) | M8: shared story, scripts, dialogs and endings |
| [#285](https://github.com/jschm42/taleweaver/issues/285) | M9: adventure switch, validator, guide and test world |

The former blocker [#276](https://github.com/jschm42/taleweaver/issues/276) (turns held the write lock during LLM calls) is done.

Gate: release 1.0 is out.

## Developer tools: in-game debug dialog

No milestone · independent, can start at any time. One issue with phases D1 to D6 as a task list.

| Issue | Feature |
| --- | --- |
| [#243](https://github.com/jschm42/taleweaver/issues/243) | Scoped session inspector, NPC editor, shared trigger tree, script patches and trigger breakpoints |

D6 (session changes back into the manifest) overlaps with [#217](https://github.com/jschm42/taleweaver/issues/217) and is aligned with it before it starts.

## Reliability: fallback provider

No milestone · independent, can start at any time. Effort M.

| Issue | Feature |
| --- | --- |
| [#246](https://github.com/jschm42/taleweaver/issues/246) | Fallback provider per model category when a quota or rate limit is reached |

## Security: adventure integrity

No milestone · independent, can start at any time. One issue with stages I1 to I4 as a task list. Effort L.

| Issue | Feature |
| --- | --- |
| [#264](https://github.com/jschm42/taleweaver/issues/264) | Hashes for library adventures, stored in `taleweaver-adventures`, so manipulated adventures are hidden and rejected on install |

I1 and I2 also change the `taleweaver-adventures` repository (index hashes, `trust/registry.json`, CI checks).

## Sessions: update to a new adventure version

No milestone · independent, can start at any time. U1 should come early, because only sessions started after it can be updated without guessing. Spec: [session_update.md](docs/specs/session_update.md).

| Issue | Feature |
| --- | --- |
| [#412](https://github.com/jschm42/taleweaver/issues/412) | Remember the version a session started with and detect outdated sessions (U1, M) |
| [#413](https://github.com/jschm42/taleweaver/issues/413) | Update a running session: plan, preview, save state and undo (U2, L) |
| [#414](https://github.com/jschm42/taleweaver/issues/414) | Changelog, `on_adventure_update` and new script variables (U3, M) |
| [#415](https://github.com/jschm42/taleweaver/issues/415) | Editor check: do running sessions survive this version? (U4, M) |

## For every phase

- A spec under `docs/specs/` before the code.
- One manifest format bump per phase that adds fields, with export, import, cloner, `.adz` and session snapshot.
- New commands go into the Play-Agent prompt, the MCP server and `twScriptApiDefinitions.ts`.
- World-Builder schema and blueprint keys, so generated worlds can use the features.
- A small test adventure in the Test-Lab per phase.

## Working on an issue

Comment "I'll take this" on an issue. An issue without an assignee is free. Close it from the PR with `Closes #<number>`.
