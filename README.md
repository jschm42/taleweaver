<div align="center">

<img src="frontend/src/assets/svg/app-logo.svg" alt="TaleWeaver Logo" width="100" height="100" />

# TaleWeaver

**Weave Living Stories. Craft and Play Immersive AI Adventures.**

An open-source, local-first interactive fiction engine combining adaptive AI storytelling with deterministic Python game mechanics, cinematic voices, and agent authoring tools.

[![License: MIT](https://img.shields.io/badge/license-MIT-0ea5e9.svg)](LICENSE)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue%203-SPA-42b883?logo=vue.js&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local%20data-003b57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ed?logo=docker&logoColor=white)

[Features](#-key-features) · [TaleClash](#-new-taleclash-card--dice-duels) · [Quick Start](#-quick-start) · [Agent Skills](#-create-with-ai-agents) · [AI Ecosystem](#-supported-ai-ecosystem) · [Docker](#-running-with-docker) · [Scripting](#-sandboxed-python-scripting)

</div>

<br />

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/gameplay.jpg"><img src="docs/screenshots/small/gameplay.jpg" alt="Comic Story Feed" /></a></td>
    <td width="33%"><a href="docs/screenshots/combat-dialog.jpg"><img src="docs/screenshots/small/combat-dialog.jpg" alt="Tactical Combat" /></a></td>
    <td width="33%"><a href="docs/screenshots/generator.jpg"><img src="docs/screenshots/small/generator.jpg" alt="AI World Generator" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Comic Story Feed</b>: dynamic AI narration with speaker portraits & comic speech bubbles</sub></td>
    <td align="center"><sub><b>Tactical Combat</b>: card-based combat with turn initiative and enemy target deck</sub></td>
    <td align="center"><sub><b>World Generator</b>: synthesize complete adventures, lore, and Python scripts from a prompt</sub></td>
  </tr>
  <tr>
    <td width="33%"><a href="docs/screenshots/character-sheet.jpg"><img src="docs/screenshots/small/character-sheet.jpg" alt="Character Sheet & Backpack" /></a></td>
    <td width="33%"><a href="docs/screenshots/loot-dialog.jpg"><img src="docs/screenshots/small/loot-dialog.jpg" alt="Containers & Spoils" /></a></td>
    <td width="33%"><a href="docs/screenshots/editor-map.jpg"><img src="docs/screenshots/small/editor-map.jpg" alt="Directed Cartography" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Character Sheet & Gear</b>: real-time gauges, equipment slots, and 24-slot backpack</sub></td>
    <td align="center"><sub><b>Containers & Spoils</b>: search chests and adversaries with item inspection and rarity tiers</sub></td>
    <td align="center"><sub><b>Directed Cartography</b>: interactive topological maps with real-time pathfinding</sub></td>
  </tr>
  <tr>
    <td width="33%"><a href="docs/screenshots/library-catalog.jpg"><img src="docs/screenshots/small/library-catalog.jpg" alt="Adventure Library & Catalog" /></a></td>
    <td width="33%"><a href="docs/screenshots/editor-script-engine.jpg"><img src="docs/screenshots/small/editor-script-engine.jpg" alt="Python Event Scripting" /></a></td>
    <td width="33%"><a href="docs/screenshots/editor-validation.jpg"><img src="docs/screenshots/small/editor-validation.jpg" alt="Dual-Tier AI Validation" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Adventure Catalog</b>: browse and download curated community campaigns and modules</sub></td>
    <td align="center"><sub><b>Python Event Scripting</b>: deterministic game logic running in a sandboxed AST interpreter</sub></td>
    <td align="center"><sub><b>Dual-Tier Validation</b>: structural graph audits paired with semantic AI story critiques</sub></td>
  </tr>
</table>

---

## 🎯 The Core Concept: Determinism Meets Narrative

Pure LLM text games often suffer from hallucinated world states: keys unlock doors that never existed, inventory items vanish, and puzzles can be bypassed with arbitrary persuasion prompts.

**TaleWeaver separates mechanics from prose via a strict 2-pass architecture:**
1. **Pass 1 (Deterministic Mechanics):** A local RPG engine validates movements, locked exits, inventory states, dice rolls, and custom Python scripts.
2. **Pass 2 (Atmospheric Narration):** The LLM translates the validated state transition into evocative prose, dynamic NPC dialogue, and comic-style panels.

The result is a responsive narrative where player choices carry genuine mechanical consequences.

---

## ✨ Key Features

<table>
<tr>
<td width="50%" valign="top">

### 🧠 Adaptive Game Master & Gameplay
- **Deterministic 2-Pass Loop:** High-speed mechanics verification followed by expressive storytelling.
- **Comic-Style Presentation:** Turn feed with speech bubbles, speaker avatars, and character stage.
- **Tactical Combat:** Turn initiative, weapon attack cards, status effects, and choreographed animations.
- **Living NPCs & Companions:** Autonomous movement, memory of interactions, gossip, and recruitable sidekicks.
- **Milestone Chronicles:** Automatic checkpoints at story beats with full rollback rewind.
- **TaleClash (Experimental Card & Dice Game):** Built-in 3-path card-and-dice duel game enabled by default, featuring 200 Core cards with artwork, 5 unique starter decks (Quick & Standard), 3 default characters, 3 default arenas, an in-game Rules tab, a Card & Deck Designer, and `.cardz` / `.deckz` sharing.
- **Adventure Journal:** Hero, quests, map, log, hints and memories share one full-screen dialog with a page column on the left; keys open each page directly (`C` hero, `I` inventory, `Q` quests, `M` map, `J` log, `H` hints, `R` memories; with `Alt` also while typing), `Esc` closes it.
- **Regions, World Map & Cut-Scenes:** Group scenes into world sections (regions), expand running sessions with the Region Builder, navigate a tiled zoomable world map with travel times and fast travel points, and play multi-slide intro, chapter, script, victory, and game-over cut-scenes.
- **Selectable Heroes & Character Library:** Adventures can offer several heroes at session start; players keep their own heroes (portraits in any image style, `.twe` import/export) under *My characters*.
- **Your Own Music:** Under *My music*, players collect audio streams (e.g. a self-hosted Navidrome) and uploaded audio files, build playlists with a description and a link (such as the artist's website), and play a playlist, or a profile with one playlist for exploring and one for fights, in their adventures. It fills the silence an adventure leaves or replaces its music, and can be switched in the profile and in-game. Featured playlists shipped with TaleWeaver are available to everyone ([details](docs/specs/player_music.md)).
- **Play-Agent (Auto-Play):** AI-driven hero mode for automated testing or guided exploration.
- **Multi-User Server & Content Ratings:** Self-registration with admin approval, onboarding wizard on first login ([details](docs/user-registration.md)), configurable age ratings (`PG` / `PG-13` / `12+`) with server-wide enforcement, and AI transparency notices before first play.

</td>
<td width="50%" valign="top">

### 🛠️ Authoring Studio & AI Tools
- **Visual Workbench:** Full CRUD editor for scenes, exits, items, NPCs, containers, switches, and quests.
- **Sandboxed Python Scripting:** Deterministic event hooks (`on_enter_scene`, `on_interact`) in a secure AST sandbox.
- **Feature Modules & Token Budget:** Toggle adventure modules (`auto` / `on` / `off`) with per-adventure Pass 1 schemas, composed rule-text fragments, GM summaries, and live token budget estimates on the **Features & token budget** editor page ([details](docs/specs/feature_modules.md)).
- **Dual-Tier Validation:** Graph reachability audits paired with LLM plot-hole detection and 1-click repairs.
- **Agent Authoring Skills & MCP Server:** Pre-packaged skills for Claude Code, Cursor, and Antigravity via `npx taleweaver-skills`, plus a built-in MCP endpoint (`2026-07-28`, OAuth/OIDC) to design, edit, and illustrate adventures from your agent.
- **Cinematic Audio & Voices:** Multi-provider TTS (Gemini, ElevenLabs, Kokoro, Browser), music generation (ElevenLabs, Suno MCP), and local Whisper STT with Push-to-Talk.
- **Private & Local-First:** Self-hosted SQLite backend, encrypted credentials at rest, zero cloud lock-in.

</td>
</tr>
</table>

---

## 🃏 New: TaleClash Card & Dice Duels

Need a break from the story? **TaleClash** is a fast card-and-dice duel built right into TaleWeaver (experimental, enabled by default). Place fighters on three paths (`Left`, `Middle`, `Right`), spend Ember and dice to boost attacks or trigger abilities, and bring your opponent's Vitality down to 0.

- **Ready to play:** 200 illustrated Core cards, 5 starter decks, 3 characters and 3 arenas.
- **Two modes:** *Quick* (15 cards, 12 Vitality) for a short match, *Standard* (30 cards, 20 Vitality) for the full duel.
- **Build your own:** design cards and decks in the Card & Deck Designer and share them as `.cardz` / `.deckz` files.

The complete rules are in the lobby's **Rules** tab ([TaleClash rules](frontend/src/content/taleclash_rules.md)).

<table>
  <tr>
    <td width="60%"><a href="docs/screenshots/taleclash-duel.jpg"><img src="docs/screenshots/small/taleclash-duel.jpg" alt="TaleClash duel board" /></a></td>
    <td width="40%"><a href="docs/screenshots/taleclash-card-library.jpg"><img src="docs/screenshots/small/taleclash-card-library.jpg" alt="TaleClash card library" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Duel Board</b>: fighters on three paths, dice and Ember, your hand at the bottom</sub></td>
    <td align="center"><sub><b>Card Library</b>: browse and filter all 200 Core cards</sub></td>
  </tr>
</table>

---

## 🤖 Create with AI Agents (Claude Code, Cursor, Antigravity)

TaleWeaver ships two ways for coding agents to design, modify, and package complete adventures from the terminal or IDE: **agent skills** that teach the agent TaleWeaver's formats, and an **MCP server** built into the backend that lets the agent work on your running TaleWeaver directly. Use them together: for example, ask Claude Code to *"design a haunted lighthouse mystery with three chapters and import it"*, and it writes the blueprint with the skill and builds, validates, and illustrates the adventure through MCP.

### Agent Skills

```bash
# Equip Claude Code with all TaleWeaver authoring skills
npx taleweaver-skills --all /path/to/project --format claude

# Or install for Antigravity / Cursor (.agents/skills/)
npx taleweaver-skills --all /path/to/project --format antigravity
```

With these skills installed, your agent can:
- Generate valid, structured blueprints (`taleweaver-adventure-concept-creator`).
- Build and import a complete adventure with scripts, validation, and visuals against a running server (`taleweaver-adventure-builder`).
- Apply atomic JSON change sets and sandbox-tested scripts to existing adventures (`taleweaver-adventure-editor`).
- Validate room reachability, locks, and progression logic before release.

See the [skills installer guide](docs/skills-installer.md) for single-skill installs and other layouts.

### MCP Server

The backend serves a [Model Context Protocol](https://modelcontextprotocol.io/) endpoint at `/mcp`. Enable it in **Admin → System → MCP Server**, create a token, and connect your agent:

```bash
claude mcp add --transport http taleweaver http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer tw_mcp_<your-token>"
```

Depending on the feature groups you enable, the agent can browse your adventure library, inspect sessions, validate blueprints, apply change sets, import manifests, run the World-Builder and Region Builder, and render images and audio server-side. The endpoint is off by default, every token is scoped to one user, and editing, generation, and deletes are separate opt-ins. See the [MCP server guide](docs/mcp-server.md) for the generic client config (Cursor, Claude Desktop, ...), HTTPS / Docker setups, and the full tool list.

---

## 🚀 Quick Start

### Automatic Setup (Recommended)

The setup script checks dependencies, sets up virtual environments, runs database migrations, and initializes configuration:

**Linux / macOS:**
```bash
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
chmod +x setup.sh && ./setup.sh
./run.sh
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
.\setup.ps1
.\run.ps1
```

Open `http://127.0.0.1:8000` in your browser. Configure your preferred LLM provider keys under **Administration → Provider Vault** and launch an adventure!

---

### Manual Development Setup

**Requirements:** Python 3.13, [Poetry](https://python-poetry.org/) 2.x, Node.js 18+

```bash
# 1. Install backend dependencies
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
poetry install
git config core.hooksPath .githooks

# 2. Environment setup & encryption keys
cp .env.example .env
poetry run python scripts/generate_fernet_key.py

# 3. Database migrations
poetry run alembic upgrade head

# 4. Frontend build
cd frontend && npm ci && npm run build && cd ..

# 5. Start backend
poetry run taleweaver
```

For hot-reloading during development:
- Backend: `poetry run taleweaver-dev`
- Frontend: `cd frontend && npm run dev`

---

## 🐳 Running with Docker

Deploy frontend and backend in a unified container with persistent data storage:

```bash
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
bash scripts/docker-setup.sh      # Windows PowerShell: .\scripts\docker-setup.ps1 (or scripts\docker-setup.bat)
```

To pull updates and rebuild the container later:

```bash
bash scripts/docker-update.sh     # Windows PowerShell: .\scripts\docker-update.ps1
```

Persistent data (`taleweaver.db`, logs, custom assets, and downloaded adventures) is stored in `DOCKER_DATA_DIR` (default `./data-docker`).

Docker ports are configured separately from local dev ports in `.env` via `DOCKER_HTTPS_PORT` (default `5173`) and `DOCKER_HTTP_PORT` (default `80`), so you can run a Docker container and a local dev instance (`FRONTEND_PORT` / `BACKEND_PORT`) side by side without port conflicts.

The nginx proxy accepts uploads (for example `.adz` imports with music and images) up to 512 MB (`client_max_body_size` in `nginx/nginx.conf`). After changing that file, reload nginx with `docker exec taleweaver-nginx nginx -s reload`.

On a slow display (for example a dev instance used over Remote Desktop), set `REDUCED_EFFECTS=true` in `.env` and restart the Vite dev server: the login and register pages then show a still background and no background music plays. Each player can also switch music off in their profile (**Account** → *Music*).

---

## 🔌 Supported AI Ecosystem

TaleWeaver leverages [LiteLLM](https://github.com/BerriAI/litellm) and direct provider adapters to support both cloud and self-hosted inference:

| Role / Capability | Recommended Models | Recommended Providers | Requirements & Notes |
|---|---|---|---|
| **World Generation** (Pass 3) | Claude 5 Opus, GPT-6 Sol/Astra, Gemini 4 Argon, DeepSeek-V4 Pro | Anthropic, OpenAI, DeepSeek, OpenRouter, vLLM / Ollama | Deep reasoning and large context to synthesize valid adventure manifests |
| **Mechanics & Rules** (Pass 1) | Gemini 3.8 flash, GPT-6 Luna, Claude 5.5 Haiku, DeepSeek-V4 flash, gpt-oss-120b | Google Gemini, OpenAI, Anthropic, DeepSeek, OpenRouter | Strict JSON schema compliance and fast entity resolution |
| **Narrative & Dialogue** (Pass 2) | Claude 5.5 Sonnet, GPT-6 Luna, DeepSeek-V4 Flash, Cydonia 24B, Qwen 3.8 27B | Anthropic, OpenAI, DeepSeek, OpenRouter, Ollama | Nuanced prose, narrator voice tone, and strict adherence to secret rules |
| **Play-Agent & Memory** (Pass 4 & 5) | Gemini 3.5 Flash-Lite, gpt-oss-120b, Qwen 3.8 27B | Google Gemini, OpenAI, Mistral, OpenRouter | Fast decision-making and token-efficient historical summarization |
| **Text-to-Speech (TTS)** | Gemini Flash TTS, ElevenLabs, Kokoro-82M (offline), Browser WebSpeech | Google Gemini, ElevenLabs, [OpenAI-compatible TTS](docs/openai-compatible-tts.md), Local Kokoro | Per-character voice mapping and cinematic storytelling |
| **Speech-to-Text (STT)** | faster-whisper (Base / Small / Medium, int8) | Local Whisper (background thread) | Zero-latency Push-to-Talk via keyboard shortcuts (`V`, `B`, `T`, `Shift`) |
| **Visual Scene Art** | FLUX 3 (BFL / Schnell), GPT Image 2.5, Stable Diffusion, ComfyUI | Black Forest Labs, Fal.ai, Local WebUI, ComfyUI | Contextual illustrations for locations, items, and NPCs |

---

## 🐍 Sandboxed Python Scripting

TaleWeaver runs deterministic game logic in an isolated AST interpreter (`backend/engine/scripting`), preventing arbitrary code execution while giving authors direct control:

```python
# Example: Triggering a secret exit when an altar is examined with an item
def on_interact(tw, target, actor):
    if target.id == "ANCIENT_ALTAR" and tw.player.has_item("RUBY_EYE"):
        tw.exits.unlock("CRYPT_DOOR")
        tw.flags.set("altar_activated", True)
        tw.story.narrate("The ruby fits the hollow. Stone grinds against stone.")
```

- **Lifecycle Hooks:** `on_enter_scene`, `on_interact`, `on_turn_start`, `on_turn_end`, `on_time_reached`.
- **API Runtime (`tw.*`):** Full control over scenes, exits, container inventories, flags, dialogue choices (`tw.dialog`), in-game clock (`tw.time`), and dynamic audio triggers.
- See the full [Scripting Engine Guide](docs/scripting_engine.md).

---

## 🛠️ Adventure Packages & Formats

Adventures are portable and shareable:
- **`.adv` / `.adz` Packages:** Versioned archives containing complete manifests, entity definitions, audio files, and generated imagery.
- **In-Game Adventure Catalog:** Direct access to the [Community Adventure Repository](https://github.com/jschm42/taleweaver-adventures) with automatic versioning and update notifications. Admins can add further sources (any HTTPS server or GitHub repository in the [library format](docs/specs/adventure_library_format.md) — see how to [host your own library](docs/custom-adventure-library.md)) and change the default one; players pick a source in the dialog.
- **MCP Server Support:** Native Model Context Protocol `2026-07-28` endpoint with legacy client compatibility, OAuth/OIDC bearer authentication, and external OIDC login for the app ([setup guide](docs/mcp-server.md)).

---

## 📜 License & Community

- **Repository License:** All original source code, documentation, and human-authored assets in this repository are licensed under the MIT License, except for adventure content. See the [`LICENSE`](LICENSE) file for the full legal text.
- **Adventure Content:** Adventures and their content are licensed under [CC-BY-NC 4.0](LICENSE-CC-BY-NC-4.0).
- **AI Transparency:** Players are told before their first game that the Game Master is an AI ([details](docs/ai-transparency.md)).
- **AI-Generated Assets:** Some image assets included in this repository were generated using third-party AI models, including Black Forest Labs' FLUX 2/3, OpenAI's GPT Image 2.5 Sunburst (`openai/gpt-image-2.5-sunburst`), and Google's Nano Banana 3 (accessed via API / OpenRouter). Under the respective providers' API terms, these outputs are generally permitted for open-source and commercial use, though purely AI-generated imagery may not be eligible for copyright protection in many jurisdictions. These assets remain subject to each provider's acceptable use policies and terms of service. Embedded provenance metadata or watermarks (such as SynthID or C2PA credentials) should not be intentionally stripped or altered to obscure their origin.
- **Community Adventures:** Submit or browse adventures at [taleweaver-adventures](https://github.com/jschm42/taleweaver-adventures).
