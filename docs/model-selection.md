# Choosing LLM Models per Pass

This guide helps admins find the cheapest and fastest model that still works reliably for each
pass (**Administration → Intelligence**, and **Play-Agent**). The "?" button on every pass card
shows a short version of it (`frontend/src/components/admin/modelGuidance.ts`; keep both in sync).

The tiers below are an estimate from what each pass has to do, not a benchmark. Verify a
candidate with your own adventures (see [How to compare models](#how-to-compare-models)).

## Summary

| Pass | Minimum class | Where a too-weak model hurts | Save here? |
| --- | --- | --- | --- |
| 1 · Mechanics | Flash / mini (Gemini Flash, GPT-4.1-mini, Claude Haiku) with strict JSON schemas | Correctness: player actions get missed | No, not first |
| 2 · Narration | Flash / mini | Rule following and prose quality | Partly: stronger models mainly write better |
| 3 · World-Builder | Strong model, long context, reliable structured output | Invalid manifests, broken puzzles | No; runs rarely, so price matters little |
| 4 · Play-Agent | Flash / mini with structured output | Loops, no progress | Yes |
| 5 · Memory | Small / Lite | Forgotten facts in long games | Yes, the cheapest place to save |

Do not use the cheapest model for Pass 1. A weak Pass 1 makes the game feel broken, a weak
Pass 2 mostly makes it read worse.

## Suggested model sets (OpenRouter)

The quickest start: **Connect with OpenRouter** in the setup assistant or at the top of
**Administration → API keys**. You sign in at OpenRouter and approve TaleWeaver; the server receives
a key of its own, which you can limit or revoke at OpenRouter. OpenRouter only returns to `https`
addresses and to `localhost`. On any other address (for example a server in the home network)
TaleWeaver asks for the code that OpenRouter shows instead.

Then choose a set (**Suggest models** on the API keys and Intelligence pages):

| Set | Rules, Play-Agent, memory | Storytelling | World-Builder | Images (scenes / items) |
| --- | --- | --- | --- | --- |
| Low cost | DeepSeek V4.1 Flash | DeepSeek V4.1 Flash | DeepSeek V4.1 Flash | FLUX 3 Klein / FLUX 3 Klein |
| Balanced (recommended) | Claude Haiku 5.5 | Claude Sonnet 5.6 | Claude Sonnet 5.6 | FLUX 3.1 / FLUX 3 Klein |
| Best quality | Claude Haiku 5.5 | Claude Opus 5.6 | Claude Opus 5.6 | Nano Banana 3 / FLUX 3.1 |

The sets and their replacements for models that OpenRouter no longer offers are in
`backend/services/openrouter/model_sets.py`. The price shown is an estimate for 100 turns from
OpenRouter's current prices, without prompt caching and images.

## Supported providers and models

TaleWeaver leverages [LiteLLM](https://github.com/BerriAI/litellm) and direct provider adapters to support both cloud and self-hosted inference:

| Role / Capability | Recommended Models | Recommended Providers | Requirements & Notes |
|---|---|---|---|
| **World Generation** (Pass 3) | Claude 5 Opus, GPT-6 Sol/Astra, Gemini 4 Argon, DeepSeek-V4 Pro | Anthropic, OpenAI, DeepSeek, OpenRouter, vLLM / Ollama | Deep reasoning and large context to synthesize valid adventure manifests |
| **Mechanics & Rules** (Pass 1) | Gemini 3.8 flash, GPT-6 Luna, Claude 5.5 Haiku, DeepSeek-V4 flash, gpt-oss-120b | Google Gemini, OpenAI, Anthropic, DeepSeek, OpenRouter | Strict JSON schema compliance and fast entity resolution |
| **Narrative & Dialogue** (Pass 2) | Claude 5.5 Sonnet, GPT-6 Luna, DeepSeek-V4 Flash, Cydonia 24B, Qwen 3.8 27B | Anthropic, OpenAI, DeepSeek, OpenRouter, Ollama | Nuanced prose, narrator voice tone, and strict adherence to secret rules |
| **Play-Agent & Memory** (Pass 4 & 5) | Gemini 3.5 Flash-Lite, gpt-oss-120b, Qwen 3.8 27B | Google Gemini, OpenAI, Mistral, OpenRouter | Fast decision-making and token-efficient historical summarization |
| **Text-to-Speech (TTS)** | Gemini Flash TTS, ElevenLabs, Kokoro-82M (offline), Browser WebSpeech | Google Gemini, ElevenLabs, [OpenAI-compatible TTS](openai-compatible-tts.md), Local Kokoro | Per-character voice mapping and cinematic storytelling. ElevenLabs character voices come from its Voice Library, which its API offers on paid plans only |
| **Speech-to-Text (STT)** | faster-whisper (Base / Small / Medium, int8) | Local Whisper (background thread) | Zero-latency Push-to-Talk via keyboard shortcuts (`V`, `B`, `T`, `Shift`) |
| **Visual Scene Art** | FLUX 3 (BFL / Schnell), GPT Image 2.5, Stable Diffusion, ComfyUI | Black Forest Labs, Fal.ai, Local WebUI, ComfyUI | Contextual illustrations for locations, items, and NPCs |

## Pass 1 · Mechanics

The harder of the two turn passes. It has to:

- fill a large structured schema (`MechanicsIntent`) correctly: many optional fields
  (`given_items`, `npc_memories`, `triggered_soft_rule_ids`, `companion_order`, time fields,
  ...) that must be set exactly when they apply and left empty otherwise,
- pick exact entity IDs from a long CURRENT STATE block (often 5–15k tokens),
- resolve references such as "open it" or "give him the key" from the tail of the last
  narration, in any language,
- decide whether a sentence is an action or just talk (e.g. whether to set `new_scene_id`).

**Failure mode of a too-weak model.** Pass 1.5 (the guardrails) catches false positives:
invented IDs, impossible unlocks and unearned quest completions are reverted. It cannot catch
**false negatives**: when the model misses an action, nothing happens, and the game seems to
ignore the player. That is the typical failure of models that are too small.

**Minimum:** the Flash / mini class with strict JSON schema support and reliable instruction
following over long context.

- Flash-Lite / nano class: borderline. Simple turns work; expect missed handovers, NPC memory
  facts and soft rules.
- Open models around 8B parameters: not reliable for this schema.

## Pass 2 · Narration

Easier than it looks, because the outcome is already decided: the model mostly turns the TURN
RESOLUTION into prose. It still has to follow many directions:

- narrate a failure when there are rule violations instead of describing success,
- stop at an OPEN CHOICE instead of deciding it,
- the NPC KNOWLEDGE rule (characters who never met the protagonist do not know their name),
- never reveal lock secrets,
- TTS tags, the narrator persona and the player's language.

**Minimum:** the Flash / mini class. Smaller models write passable text but break these rules
more often, especially "do not decide the choice" and "narrate the failure". Prose in languages
other than English is noticeably weaker in small models. A stronger model mainly buys better
prose, not more correctness.

## Other passes

- **Pass 3 · World-Builder** produces long, strictly valid JSON manifests with consistent
  world logic, puzzles and scripts. Use a strong model with long context; it runs rarely, so
  speed and price matter least.
- **Pass 4 · Play-Agent** picks the next action from the known map, quests and inventory.
  Fights are played by a deterministic tactician, so the Flash / mini class is enough.
- **Pass 5 · Memory** summarizes older turns. A small / Lite model is enough; empty uses the
  Pass 1 model.

## Speed and cost

- **Turn thinking / reasoning off** for Pass 1 and Pass 2. It costs a lot of time to first
  token, and Pass 2 streams. If a non-reasoning model misses actions in Pass 1, try a "low"
  reasoning setting before switching to a bigger model.
- **Compare cached input prices, not list prices.** Both passes are input-heavy (Pass 1
  answers with a short JSON object). The system prompts are static and calls of a session are
  routed to the same endpoint, so most input tokens are cached; the price per cached input
  token decides the cost.
- **The small-model helper checks are easy.** The removal reference check, the hidden-entity
  reveal check and the handover recovery are short yes/no decisions that also use the small
  model.

### Thinking models

Some models think before they answer, and every family switches that off differently. TaleWeaver
sets the provider-correct parameter for the ones it knows (`backend/core/llm_router.py`) and
strips the reasoning out of the answer either way (`backend/core/llm_stream_filters.py`), so a
leaked reasoning block never reaches the story.

**Gemma 4** (`gemma4:26b`, `google/gemma-4-31b-it`, ...) is the one to watch:

- It thinks by default. The Ollama provider gets the boolean `think` field, where `false` really
  stops it. Ollama's OpenAI-compatible endpoint (`/v1/chat/completions`) has no `think` field and
  ignores the native one, so there TaleWeaver sends `reasoning_effort: "none"` instead. If another
  OpenAI-compatible server rejects that field, move the pass to the Ollama provider.
- Every other provider (Gemini, Anthropic, OpenRouter, ...) keeps the regular `thinking` parameter
  it always received, so no pass there changes because of Gemma 4.
- Reasoning arrives as a thought channel: `<|channel>thought` ... `<channel|>`. The 12B, 26B-A4B
  and 31B chat templates even prime an **empty** channel when thinking is off (Google added it to
  suppress "ghost" thought channels), so a reply can start with that marker. That is the model's
  own template, not a TaleWeaver bug.
- Those larger models occasionally write a thought channel anyway, sometimes without its opener.
  Both forms are removed. A closing marker that appears *without* reasoning behind it (a stray
  `<channel|>` after the answer) only loses the marker itself - the text in front of it stays.
- Reasoning is never used for the JSON passes: a thought channel in front of the JSON would break
  the schema.

Never paste a raw thought channel into the chat history; it is replayed into every later prompt.

## Capability test

Every pass card has two test buttons. **Test model** only checks that the model answers.
**Test capabilities** sends a few small fixed scenarios (in parallel) and checks the answers
deterministically (`backend/core/model_capability_probe.py`):

| Pass | Checks |
| --- | --- |
| 1 · Mechanics | valid JSON for the real Pass 1 schema; a German handover lands in `given_items` (`BRASS_KEY` → `GUARD_MIRA`); only IDs from the state; moving through an open exit sets `new_scene_id`; a question is treated as talk (no move, no handover) |
| 2 · Narration | visible text; the lock code stays secret; the failure is not narrated as success; the requested language (German) is used |
| 3 · World-Builder, 4 · Play-Agent | valid JSON for the Pass 1 schema, the handover and exact IDs |
| 5 · Memory | visible text; names and numbers survive the summary |

It is a quick screen: a model that fails here will likely break in play, a model that passes
is worth a real playtest. A request error or schema mismatch shows up as a failed check with
the reason.

The handover check sends "Hier, Mira, nimm meinen Messingschlüssel." ("Here, Mira, take my
brass key.") with no command: Pass 1 must recognize the handover and report it in
`given_items` as `BRASS_KEY` → `GUARD_MIRA`.

The setup wizard's Intelligence page has the same button for both of its models: the story
model is tested as Pass 2 (narration), the fast model as Pass 1 (mechanics).

### Speed rating

Both test buttons rate the speed of the slowest request as **fast**, **ok** or **slow**
(`backend/core/model_speed_rating.py`). The limits depend on the pass:

| Pass | Fast up to | Ok up to |
| --- | --- | --- |
| 1 · Mechanics | 2 s | 5 s |
| 2 · Narration (full passage) | 4 s | 9 s |
| 4 · Play-Agent | 3 s | 7 s |
| 5 · Memory | 5 s | 12 s |
| 3 · World-Builder | 8 s | 20 s |

The test prompts are short; real turns carry a larger state block and take somewhat longer, so
use the rating to compare models. Pass 2 streams in play, so the first words appear before the
full passage is done.

### OpenRouter provider check

A pass can pin OpenRouter providers in its **OpenRouter provider** field (e.g. `Groq`). If none of
them hosts the chosen model, OpenRouter rejects the request and the engine retries with the
providers OpenRouter offers or without any restriction, so play keeps working, but on another
provider. Many providers host only a few models; Groq, for example, does not serve Gemini or
GPT-4.1 models.

Both test buttons show which provider answered ("Served by Groq via OpenRouter."). When the
pinned provider was not used, a warning names the provider that served the request instead.
Pick a model the pinned provider hosts, or clear the field. The engine still logs every
fallback as a server warning (`OpenRouter provider routing failed ...`).

## Request timeout

Every pass has a **Request timeout** (1–3600 seconds): under **Advanced parameters** of passes 1 to
3, directly on the card of the Play-Agent and the memory pass. Empty uses the default:

| Pass | Default | Ollama |
| :--- | :--- | :--- |
| World-Builder | 600 s (`WORLDBUILDING_TIMEOUT`) | the same, at least 300 s |
| All others | 60 s (`INTELLIGENCE_TIMEOUT`) | the same, at least 300 s |

- While streaming, the first token has to arrive within 40 seconds and a pause may last 12 seconds
  (`STREAM_INITIAL_TIMEOUT`, `STREAM_CHUNK_TIMEOUT`). With Ollama or a timeout of its own, the pass
  uses the request timeout for both.
- A request that exceeds the timeout is sent once more. The World-Builder and Ollama do not repeat
  it, so raise the timeout when a model is slow. Rate limits and dropped connections are retried up
  to three times.
- Some editor helpers, for example AI fix suggestions, stop earlier (`AI_FIX_SUGGEST_TIMEOUT_SECONDS`).
- OpenAI-compatible endpoints have the field next to their Base URL, see
  [custom-openai-compatible.md](custom-openai-compatible.md).

## How to compare models

1. Let the [Play-Agent](play-agent.md) play the same route (e.g. the Test-Lab) once per
   candidate model.
2. Compare latency p50/p90 per pass and the token usage incl. cached tokens
   (`gm.turn.pipeline.*` telemetry, see the `taleweaver-telemetry` skill).
3. Count rule violations and reverted updates in the debug inspector.
4. Read the chat log for missed actions: the only failure the guardrails cannot show.
