# Input Modes: Commands Without the Interpreter Call

Status (2026-12-27): **phases 0 and 1 implemented**, phases 2 to 4 are planned
as [Phase 1d](https://github.com/jschm42/taleweaver/milestone/16): #383, #384 and #385 (phase 2), #386 (phase 3), #387 (phase 4).

| Built | Where |
| --- | --- |
| Token usage of all LLM calls of a turn: `llm_usage` in the `final` event, log event `gm.turn.pipeline.usage` | `backend/core/turn_usage.py`, recorded by `GameMasterLLM` |
| Arrivals and the prologue without Pass 1 | `backend/engine/turn/interpreter_gate.py` |
| `/inspect` and `/search` pass their target to the visibility guard without an LLM call | `turn_manager.py` |
| Context menu sends `/push`, `/pull`, `/rest`, `/search`, `/look` (saves tokens only from phase 2 on) | `gameCommandService.ts` |

The sections *Where the tokens go today* and *Findings* describe the state before phase 1.

## Problem

A narrated turn makes two large LLM calls. Pass 1 (small model) works out what the player did;
Pass 2 (complex model) tells it. Pass 1 is only needed because free text has to be understood.
`/open Chest` already says what the player does, yet today it is rewritten into the sentence
"Open Chest. If this reveals any contents, ..." and sent through Pass 1 to be understood again.

Goal: the player chooses between commands, free text or both. A command never pays for
interpretation, free text does, and the player can see the difference before sending.

## Where the tokens go today

Estimated input tokens per call (`scripts/prompt_token_budget.py`, chars / 4) for four local
sessions, all of the adventure *Test-Lab* in `rpg` mode:

| | Pass 1 | Pass 2 (without chat history) |
| --- | --- | --- |
| Range | 7,584 to 8,449 | 5,803 to 6,231 |
| Share of the two | 55 to 58 % | 42 to 45 % |

Limits of these numbers:

- Chat history (up to `max_memory_turns` turns, default 10) is only added to Pass 2, so the real
  share of Pass 1 is lower in a running game.
- They are input tokens. Pass 1 uses the cheaper model, so the share of the *cost* is lower
  than the share of the *tokens*, unless both passes use the same model.
- One adventure is not a benchmark. Phase 0 adds the missing measurement.

### What each input costs now

| Input | Pass 1 | Pass 2 |
| --- | --- | --- |
| `/take`, `/drop`, `/equip`, `/unequip`, `/consume`, `/craft`, `/switch`, `/container_*`, `/save`, `/roll` | no | no (`/take` may trigger a reaction) |
| `/greet` | only with open soft rules | yes |
| `/inspect` | only with open soft rules or discoverable hidden entities | yes |
| `/open`, `/read`, `/search`, `/look`, `/listen`, `/rest`, `/push`, `/pull`, `/use`, `/combine`, `/say` | **yes** | yes |
| `/give_items` (reaction), `/talent` | **yes** | yes |
| `/rest <duration>` | only while progress needs the Game Master's judgement | yes |
| `/traverse_exit`, `/fast_travel` (arrival), opening prologue | **yes** | yes |
| Free text | yes | yes |

Findings:

1. **Arrivals pay for Pass 1 although nothing was asked.** `narrate_arrival` runs the full cycle
   with `arrival_narration = True`, which ignores the Game Master's scene changes and fires no
   `on_interact`. The engine has already moved the player. The same holds for the prologue.
2. **Some buttons send free text.** The context menu sends `Push X`, `Pull X`, `Rest`,
   `Search the area` and `Look around` without a slash.
3. **Players lack commands the Play-Agent has.** `/go`, `/travel` and `/unlock` are resolved in
   `engine/agent/agent_actions.py` (also used by MCP play), not in `CommandParser`.
4. **`narration_only` is too blunt to extend.** It skips Pass 1 *and* the guardrail chain, and
   leaves `game_event` empty, so the reveal check after the narration does not run either.
5. **A hidden helper call.** `/inspect X` is rewritten to `Inspect X`, so
   `_extract_inspect_or_search_target` no longer sees the slash and may ask the small model for
   a target the command already named (only when the text matches an out-of-reach entity).

## Player setting

`Input mode`, in the in-game settings (Narrator tab), with a default in the player profile:

| Mode | Commands and clicks | Free text |
| --- | --- | --- |
| **Commands + free text** (`hybrid`, default) | no interpreter call | interpreter call |
| **Commands only** (`commands`) | no interpreter call | not sent; the input bar offers a choice |
| **Always interpret** (`interpret`) | interpreter call | interpreter call (today's behaviour) |

In `commands` mode, plain text is never silently turned into something else. The input bar keeps
the text and offers **Say it** (`/say`, no interpreter call) and **Send once as free text**
(interpreter call). Treating it as speech automatically would be wrong: "I take the key" would be
narrated without the key being taken.

The slash decides, never the wording. This keeps the no-keyword-gating rule
(`.claude/rules/gameplay-guardrails.md`) and works in every language. The existing typed forms
`give <item> to <npc>` and `use <talent>` stay as they are.

## Engine design

### Command resolver replaces the rewritten sentence

New package `backend/engine/turn/commands/`, one small resolver per command family:

```python
@dataclass(frozen=True)
class ResolvedCommand:
    event: GameEvent          # what Pass 1 would have returned
    player_action: str        # neutral sentence for Pass 2 and the chat history
    facts: str = ""           # outcome for the narrator, e.g. container contents
    refusal: str = ""         # not possible: system message, no LLM call at all
```

`_run_llm_cycle` gets `resolved: ResolvedCommand | None`. With it, Pass 1 is skipped and
`resolved.event` runs through the **same** `run_guardrail_chain`, triggers, progress checks and
Pass 2 as an interpreted event. There is one rule path, not two. `narration_only` stays for pure
reaction narrations.

| Command | Resolution without Pass 1 |
| --- | --- |
| `/open` | container lookup and lock check, contents as `facts`; locked is a refusal naming `/unlock` |
| `/unlock <target> [with <item> \| code <code>]` | new for players, through `player_unlock_port` |
| `/go <exit>`, `/travel <place>` | new for players; move the lookup out of `agent/` and share it |
| `/read` | readable text as `facts`, existing read hooks |
| `/push`, `/pull` | target lookup, `on_interact` triggers |
| `/use A \| B`, `/combine A \| B` | recipe check as in `/craft`, else key on lock, else "nothing happens" |
| `/search`, `/look`, `/inspect` | target lookup; reveals as described below |
| `/rest`, `/listen`, `/say`, `/greet` | no state change; triggers and conversation beat as today |
| `/give_items`, `/talent` | the engine has applied the outcome; Pass 2 narrates the reaction |

Ambiguous or unknown targets are answered with a system message listing the candidates. This is
free and never falls back to an LLM call.

### What only the Game Master can judge

Skipping Pass 1 also skips its judgement. This is the main risk of the feature:

| Judged by Pass 1 | Without Pass 1 |
| --- | --- |
| Quests, awards, chapters and endings **with** hard rules or guards | still work (`apply_out_of_turn_progress`) |
| The same **without** hard rules | never complete |
| Soft rules | never trigger |
| Hidden entities found by a description | see below |
| NPC memory, world memories | no new entries from this turn; the next Pass 1 may catch up (see *Actions since the last interpreter run*) |
| Skill checks, handovers inside speech, companion orders in speech | do not happen; use the command or free text |

A chapter without hard rules completes only through `sequence_completed` from Pass 1 or through a
script, so a commands-only player can get stuck. Three measures:

1. **Judgement gate (`hybrid` only).** A command still runs Pass 1 while the active chapter has
   open soft rules, or no hard rules of its own; without an active chapter, while the win
   condition is prose without a guard (`interpreter_gate.judgement_reason`). Arrivals use this
   gate since phase 1. The prologue follows no player action and always skips Pass 1. `/greet`
   and `/inspect` still use only `has_open_soft_rules` until phase 2. The turn is marked *interpreted* in the UI, with the reason.
2. **"Ask the Game Master to judge" (`commands` mode).** A button for the existing `/rule-pass`,
   which evaluates the situation once. The cost is the player's explicit decision. It is shown
   only while the gate above would apply.
3. **Author check.** The validator gets `needs_interpreter`: it lists chapters, quests and awards
   without hard rules, plus soft rules. The start dialog shows the result as *Playable with
   commands only* or *Some steps need free text*.

**Hidden entities:** `/search` and `/inspect` first use the deterministic reveals (guards,
`reveals_item_id`, parent of the searched object). Only if undiscovered candidates remain does the
existing small reveal check run. It is a short prompt instead of the full Pass 1, but it is an LLM
call, so `commands` mode is described as "no interpreter call", not as "one call per turn".

### Actions since the last interpreter run

Pass 1 sees the live state and the last 400 characters of the Game Master's narration. An action that
skipped it is therefore visible only through the state it left behind: what was said with `/say`, or
which object was pushed, is lost to the next judgement. With phase 2 many more actions skip it.

So every turn without Pass 1 notes its `player_action`, and the next Pass 1 gets these notes as a
block ACTIONS SINCE YOUR LAST RUN in the latest user message:

- **No extra call.** The list rides along with the next Pass 1 that runs anyway (free text, the
  judgement gate or `/rule-pass`).
- **Bounded.** Only the newest entries, each clipped; the limits are set with a token measurement.
- **Context, not a request.** The engine has already applied these actions. Pass 1 may use them to
  judge soft rules, goals and NPC memories, and must not apply their effects, dice or item moves again.
- **Stored in `entity_states`**, so it is part of every checkpoint, and emptied in the commit that
  applies the outcome of that Pass 1. A failed turn keeps it.

Open: an NPC memory is only kept for a character in the current scene, so a fact told with `/say` to
someone the player has since left needs its own rule.

Source: [discussion #302](https://github.com/jschm42/taleweaver/discussions/302).

### Rule modes

`rpg` and `story` run the mechanics pass, `chat` the progression pass; the resolver replaces
both. The adventure generator chat has no commands and is excluded.

## Making the difference visible

Before sending, the input bar shows a small label next to the text:

- `/open Chest`: **Command** · *no interpretation needed*
- `I open the chest`: **Free text** · *extra AI call to interpret*

After the turn, the `final` event carries `llm_usage` (`calls`, `input_tokens`, `output_tokens`,
`cached_tokens`, `interpreted`, `estimated`, and the same numbers per group in `groups`:
`interpreter`, `narration`, `other`). Phase 3 adds the `reason` of a gated command. The client shows it per message on demand and as a
session total in the settings dialog, split into interpreter, narration and other. Values that the
provider did not report are marked as estimates.

The command popup marks each command: *no AI call*, *narration only*.

| Place | Content |
| --- | --- |
| `frontend/src/content/help/playing.md` | the turn section: commands, free text, and what each costs |
| new `frontend/src/content/help/saving-tokens.md` | modes, command table with cost, limits, turn memory and narration style as further levers |
| `help/interface.md`, `help/settings-and-models.md`, `help/faq.md` | label, setting, "Why does the game use so many tokens?" |
| `/help` output, `utils/commands.ts` | complete command list incl. `/go`, `/travel`, `/unlock`, cost marker |
| `README.md`, `docs/model-selection.md` | the choice in short; Pass 1 is optional per turn |
| `docs/mcp-server.md` | the same cost rule for MCP play |
| `docs/world-builder-syntax.md`, concept creator and editor skills | give chapters and quests hard rules so that they work without the interpreter |
| `.claude/rules/architecture.md` | the resolver path next to Pass 1 |

The setup wizard and the start dialog get one sentence and a link to the help article.

## Data

- `session_states.input_mode` (`hybrid` / `commands` / `interpret`, default `hybrid`), Alembic
  migration, `PATCH /sessions/{id}`, sheet snapshot, session copier. Same path as
  `silent_protagonist`.
- `User.game_settings["input_mode"]` as the default for new sessions
  (`USER_SCOPED_GAME_SETTING_KEYS`).
- No manifest change. This is a player choice, not an adventure property.

Existing sessions also get `hybrid`: they keep their free text and only save on commands. Anyone
who relied on the Game Master judging every command switches to `interpret`.

## Phases

| Phase | Content | Effect |
| --- | --- | --- |
| **0 Measure** (done) | log tokens of every LLM call per turn (before, only narration logged `gm.turn.pipeline.tokens`), `llm_usage` in the `final` event | baseline; proves the savings |
| **1 Free savings** (done) | arrivals and prologue without Pass 1 (behind the judgement gate), context menu sends commands, target passed to the inspect guard | saves without any new setting |
| **2 Resolver** | `ResolvedCommand`, resolvers for the table above, `/go` `/travel` `/unlock` for players, list of skipped actions for the next Pass 1 | commands skip Pass 1 |
| **3 Choice** | setting, input label, commands-only behaviour, judge button, usage display, all docs | the visible feature |
| **4 Authors** | `needs_interpreter` check, start dialog note, World-Builder prompt asks for hard rules | commands-only works in more adventures |

Phases 2 and 3 ship in the same release; otherwise commands change behaviour without a way back.

## Tests

- Every resolved command: Pass 1 is not called (mock raises), the guardrail chain runs, and the
  state matches the interpreted event for the same action.
- Refusals and ambiguous targets make no LLM call.
- Gate: open soft rule, or active chapter without hard rules, runs Pass 1 in `hybrid` and not in
  `commands`; `interpret` always runs it.
- An adventure with hard rules only is won from start to end in `commands` mode with Pass 1 mocked
  to fail.
- Skipped actions reach the next Pass 1 once, are not applied a second time, stay within the limit
  and survive a failed turn.
- Arrival: quests with `required_scene_id` still complete without Pass 1.
- Frontend: label per input, plain text in `commands` mode is not sent, help content test.

## Decisions

All three were accepted as recommended (2026-12-27).

1. **Default `hybrid`?** Recommended. `interpret` as the default would change nothing for the
   players who complain about usage.
2. **Gate in `hybrid`?** Recommended: progress before savings. Without it, commands are always
   cheap, but soft-rule chapters can stall unnoticed.
3. **`/say` without Pass 1?** Recommended. Consequence: NPC memory learns nothing from `/say` in that
   turn, and "Here, take my key" hands nothing over. Free text still does both.

Added 2027-01-01: the next Pass 1 gets the list of actions that skipped it (phase 2).

## Out of scope

Commands that also skip Pass 2, for example showing the authored description for `/inspect`. The
resolver makes this possible later, as a separate setting.
