# Where a turn's tokens actually go

A narrated turn makes two large LLM calls. Pass 1 works out what the player actually did. Pass 2
writes it. Pass 1 exists only because free text has to be understood: `/open Chest` already says
exactly what happens, yet it is still rewritten into the sentence "Open Chest. If this reveals any
contents, ..." and sent through Pass 1 to be understood a second time. Removing that call is planned,
not shipped; this guide marks what works today and what does not yet.

This guide collects the per-turn cost in one place, and the levers that are already in the code.
The source documents are `docs/specs/input_modes.md`, `docs/model-selection.md`,
`docs/mcp-server.md` and `docs/specs/staged_world_generation.md`.

## The two calls

These are estimates from `scripts/prompt_token_budget.py`, which approximates four characters per
token, over four local sessions of the Test-Lab adventure in `rpg` mode:

| | Pass 1 | Pass 2 (without chat history) |
| --- | --- | --- |
| Input tokens | 7,584 to 8,449 | 5,803 to 6,231 |
| Share of the two | 55 to 58 % | 42 to 45 % |

The part of the pipeline that decides what happened is the larger half.

Three caveats, because these numbers are easy to overread. Chat history (up to `max_memory_turns`,
default 10) is only added to Pass 2, so in a running game Pass 1's real share is lower than 55 %.
These are input tokens, not cost, and Pass 1 normally runs on the cheaper model, so the saving per
skipped call depends on your own model pairing. And one adventure is not a benchmark: four sessions
of a single small adventure give a range, not a law.

## What already skips Pass 1

Shipped in phases 0 and 1:

- `/take`, `/drop`, `/equip`, `/unequip`, `/consume`, `/craft`, `/switch`, `/container_*`, `/save`
  and `/roll` never needed the interpreter. `/take` may still trigger a reaction, but the
  interpretation call is gone.
- The prologue no longer runs it, and arrivals only while the story's progress needs the Game
  Master's judgement (open soft rules, or a chapter or win condition without a deterministic guard).
- `/inspect` skips it unless the active chapter has open soft rules or the scene still hides
  something to discover.
- `/inspect` and `/search` pass their target straight to the visibility guard, without an LLM call to
  find it. `/search` itself still runs Pass 1.
- `/greet` pays for Pass 1 only while the active chapter has open soft rules.
- Every turn reports `llm_usage` in the `final` event: calls, input and output tokens, cached tokens,
  and whether the turn was interpreted, split into interpreter, narration and other. The point of
  this field is that you can check the claim above per message instead of trusting it.

Everything else still pays for Pass 1 today, including `/open`, `/read`, `/search`, `/look`, `/listen`, `/rest`,
`/push`, `/pull`, `/use`, `/combine`, `/say` and `/talent`. The resolver that removes those calls is
phase 2. `/rest` with a duration already skips it like an arrival does. Phases 2 to 4 are planned,
not shipped, and phases 2 and 3 are meant to land together so that commands cannot change behaviour
without a way back.

## The planned input modes (not shipped)

None of the modes below can be chosen yet; they are planned as
[Phase 1d of the roadmap](https://github.com/jschm42/taleweaver/milestone/16). The rule behind them: the slash decides, never the wording. That is deliberate. Keyword gating would break in every
language, and it would make "I open the chest" behave differently from "open the chest" for no reason
a player could predict.

`hybrid` will be the default: commands avoid the interpreter call, free text costs one. A
`commands` mode will never silently convert plain text and will offer "Say it" (a `/say`, no
interpreter) or "Send once as free text". Turning "I take the key" into speech automatically would be
wrong, because the key would then be narrated and not taken.

## What skipping Pass 1 costs you

This is the part that decides whether the saving is worth it, and it is why `hybrid` will gate savings
behind progress rather than giving them unconditionally:

| Judged by Pass 1 | Without it |
| --- | --- |
| Chapters, quests and awards with hard rules or guards | still work |
| The same without hard rules | never complete |
| Soft rules | never trigger |
| NPC and world memories | no entry from that turn |
| Skill checks, handovers inside speech, companion orders in speech | do not happen |

So in `hybrid` a command will still run Pass 1 while the chapter has open soft rules or no hard rules
of its own, as arrivals already do today. Progress before savings. For commands-only play an "Ask the
Game Master to judge" button is planned, which evaluates the situation once, so that you decide when
to pay for it. The command behind it, `/rule-pass`, exists already.

Pass 1 will also get a short list of the actions that skipped it since its last run, so a later
free-text message can catch up on them without an extra call.

## The author's side of the bill

Most of the token cost is created before anyone plays, and that is where the levers are larger.

**Build on the subscription you already pay for.** The MCP server at `/mcp` is documented for Claude
Code, Claude Desktop, Cursor, Antigravity and Codex. Enable it under Admin, System, MCP Server, create
a token, then point your client at it:

```
claude mcp add --transport http taleweaver http://127.0.0.1:8000/mcp --header "Authorization: Bearer tw_mcp_..."
```

Authoring then runs through the Claude plan instead of a metered API key: the API bill starts when you
play, not when you write. Two caveats. Your plan's own rate limits apply, so a long generation run can
hit them. And this is an authoring setup, not a way to play for free.

**Install the authoring skill instead of pasting documentation.** `npx github:jschm42/taleweaver --list`, then
install `taleweaver-adventure-concept-creator` into your project, with `--format claude` for the Claude
Code layout or the default for the Antigravity layout. The installer brings the companion documents
along, `world-builder-blueprint-manual.md`, `world-builder-syntax.md` and `scripting_engine.md`, so the
agent has the rules at hand and you stop spending tokens pasting them into every conversation.

**Give chapters and quests hard rules.** A deterministic guard means a command-only player can
complete them without the interpreter. The validator reports which parts need it, as "Playable with
commands only" or "Some steps need free text".

**Author incrementally over MCP instead of regenerating.** The MCP server exposes
`validate_blueprint`, `list_change_set_operations` and `apply_adventure_changes`, which defaults to a
dry run and blocks a commit that would introduce new errors. Inspect, dry-run, commit. You do not pay
for a whole new world to move one NPC. The agent reads the syntax and scripting docs as MCP resources,
so you are not pasting documentation into its context either. `suggest_story_idea` uses the configured
small model. Claude Code, Cursor, Antigravity, Codex and Claude Desktop are all documented clients.

**Generate regions on demand, not the world up front.** `generate_region` builds one planned section
when you get there, which is also how long-running campaigns stay inside the context window.

**Route models per pass, and do not put the cheapest one on Pass 1.** Pass 1 is the harder job:
picking exact entity IDs out of a 5k to 15k token state block, resolving references like "open it" or
"give him the key", and deciding whether a sentence is an action or just talk. Pass 1.5 catches
invented IDs and impossible unlocks, but it cannot catch a missed action: nothing happens, and the game
feels broken while the prose looks fine. Open models around 8B parameters are not reliable for that
schema. Pass 2 mostly needs the Flash or mini class. Memory summarization is the cheapest place to
save. Turn reasoning off for both turn passes, and compare cached input prices rather than list prices.

**Spend on images only where you have to.** `upload_visual` exists, and `generate_adventure_visuals`
can batch only the missing assets instead of rerendering everything.

**Measure on your own machine.** `scripts/prompt_token_budget.py` breaks down the per-block share, and
the editor page "Features & token budget" runs live in-memory estimates on your latest session without
modifying stored data. Feature modules that are switched off also leave their fields out of the Pass 1
schema, so turning off a module you do not use removes real tokens and not just UI.

## The failure mode nobody budgets for

Generating an adventure in one call fails at the model's output cap, and it fails expensively. One
attempt in this project, with a model whose configured limit was 200,000, stopped at 65,536 output
tokens, 19,682 of them reasoning. The manifest JSON was cut off and the whole generation failed.

Nothing of that output survives, and the tokens the run already spent are spent. What does survive is
your configuration, at both levels. A failed adventure generation keeps the request it was started
with, so the *Generate adventure* page can be reopened with the story idea and the settings already
filled in (`GET /adventures/{id}/generation-request`). A failed region build keeps its last settings
and offers **Retry...** with the same brief, context and options
(`docs/specs/region_builder.md`, 8.3). You lose the money, not the form.

The staged world generation in `docs/specs/staged_world_generation.md` is written down and not
implemented. The region builder is the shipped way to get most of the same effect: build the skeleton,
then one region at a time, so a failure costs one region instead of the whole world.

## Sources

- `docs/specs/input_modes.md`, for the per-input cost table, the phases and the judgement gate
- `docs/model-selection.md`, for the per-pass model guidance
- `docs/mcp-server.md`, for the authoring tools and clients
- `docs/skills-installer.md`, for the skill installer and its companion documents
- `docs/specs/staged_world_generation.md`, for the output-cap failure and the planned staging
- `scripts/prompt_token_budget.py` and the editor page "Features & token budget", to measure it
  yourself rather than taking these numbers on faith
