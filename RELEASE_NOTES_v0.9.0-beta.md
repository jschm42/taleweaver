# TaleWeaver v0.9.0-beta: TaleClash, Regions, Cut-Scenes, MCP & Token Budget

**TaleWeaver v0.9.0-beta** brings a major wave of gameplay, authoring, and platform features. The biggest additions are **TaleClash** (a built-in card-and-dice dueling game, enabled by default as an experimental feature), **world regions & the Region Builder** with a tiled zoomable world map, **cut-scenes**, the **feature module registry & token budget** (Milestone 1 / Phase T, 8/8 complete), a **built-in MCP server with OAuth/OIDC**, **music playlists & ElevenLabs music generation**, **multi-user registration & content ratings**, and the upgrade to **Python 3.13**.

This release introduces **adventure format 1.7.0** (neutral tick time model, native status effects, consumable triggers, regions, cut-scenes, feature switches). Earlier format adventures continue to import and play unchanged.

---

## Major Highlights

### 1. TaleClash (Experimental Card & Dice Game)

* Enabled by default as an experimental side game (planned to later integrate directly into TaleWeaver adventures with collectible card loot).
* **200 built-in Core cards** with default WebP artwork, **5 unique starter decks** (Quick 15 cards / 12 Vitality and Standard 30 cards / 20 Vitality), **3 default characters** (Lord Bone, Gronk, Vespera), and **3 default arenas** (Boneyard, Bone Pit, Cinder Foundry).
* **Tactical dice & combat:** Boost attacks, activate or sacrifice fighter abilities, pay matching pair/triple dice costs, trade a die for Ember, or reroll. Simultaneous strikes, **Blocking**, and 14 keywords (`Swift`, `Warden`, `Breakthrough`, `Tough`, `Wall`, `Thorns`, `Ranged`, `Soaring`, `Skywatch`, `Sluggish`, `Spark`, `Echo`, `Lucky`, `Twin`).
* **In-game Rules tab** inside the TaleClash lobby (compact player-facing guide).
* **Card & Deck Designer** with AI prompt enhancement, inline credits, `.cardz` / `.deckz` import/export, and arena tile picker modal.
* Core cards and starter decks carry default credits (`© 2026 by Jean Schmitz`, `CC BY 4.0`). Core originals stay read-only; artwork changes apply only to own copies.

### 2. Feature Modules & Token Budget (Phase T — Milestone 1 Complete)

* **GM summary condensation (`#181`):** Condenses long story text once into a compact GM summary; full story text and future chapters never leak to the Game Master (`#220`).
* **Prompt token budget measurement (`#182`):** Breaks down exact Pass 1 and Pass 2 token shares per block (`scripts/prompt_token_budget.py`).
* **Slimmer character sheets & capped scene decor (`#183`, `#184`):** Sends talents/actions at pass-appropriate detail without empty fields; Pass 2 caps scene `decorative_objects` to 4 entries.
* **Feature module registry (`#185`):** `backend/engine/features/` with `auto` / `on` / `off` switches stored in `adventure_templates.features`, propagated through exports/imports/clones, and validated with `feature_off_has_content`.
* **Per-adventure Pass 1 schemas (`#186`):** Cached `mechanics_intent_for(disabled_fields)` omits fields of disabled modules from `MechanicsIntent`.
* **Composed rule texts & legacy switch helpers (`#187`):** `backend/engine/features/rules.py` adds read-through helpers for `clock_enabled`, `fast_travel_enabled`, `audio_enabled`, `npc_conversations`, and `rule_enforcement_mode`, and omits `TIME`, `npc_memories`, and NPC banter fragments when disabled (byte-identical when all modules are on).
* **Editor page "Features & token budget" (`#188`):** Toggle modules and run live in-memory token estimates on the latest session without modifying stored data.

### 3. Regions, Region Builder & World Map

* Group scenes into **world sections (regions)**, with a region filter across editor lists and a **default region** for every adventure.
* **Region Builder:** Plan and generate new regions (with blueprints, gateways, images, voices, and validation) to expand running sessions dynamically.
* **Tiled, zoomable world map** with world/local map toggle, travel time on exits, and fast travel points.
* **Scene furnishing:** "Furnish room" and "Furnish region" generate background decorations and optional usable objects.

### 4. Cut-Scenes

* Multi-passage slide cut-scenes at **adventure intro**, **chapter starts**, **victory / game over**, and from Python scripts.

### 5. Music Playlists, Featured Playlists & Audio Providers

* **My music:** Collect audio streams and uploaded files, organize playlists with descriptions and artist links, and assign exploring/combat playlists per profile.
* **Featured playlists** shipped with TaleWeaver for all players.
* **ElevenLabs music generation** and Suno MCP fixes.

### 6. Built-In MCP Server & OAuth / OIDC

* Embedded Streamable HTTP `/mcp` endpoint (MCP `2026-07-28`) with scoped access tokens and separate opt-ins for reading, editing, world/region generation, and server-side media rendering.
* **OAuth / OIDC** support for both MCP clients and external app login, plus optional self-signed HTTPS setup snippets in Admin.

### 7. Multi-User Registration, Content Ratings & AI Transparency

* **Self-registration** with admin approval and a first-login onboarding wizard (`#103`).
* **Content ratings & guidelines:** `PG` / `PG-13` / `12+` age ratings across adventures, cards, and decks, a server-wide age-rating enforcement switch, author content guidelines injected into narration, and the `taleweaver-content-audit` skill.
* **AI transparency:** First-game notice informing players that the Game Master is an AI (`#260`), plus IPTC XMP `trainedAlgorithmicMedia` provenance metadata on AI-generated images (`#261`, `#262`).

### 8. Format 1.7.0, Adventure Journal & Editor Improvements

* **Neutral tick time model**, **native status effects** (format `1.7.0`), **consumable triggers**, and **dynamic chapter fixes** (`#259`).
* **Unified full-screen Adventure Journal** with keyboard shortcuts (`C`, `I`, `Q`, `M`, `J`, `H`, `R`, `Esc`).
* **Selectable heroes** and personal **My characters** library.
* **Speaking protagonist** option, separate listening toggle, and Enter-to-listen.
* **Editor upgrades:** Item holders & copies, searchable Items & Characters pages, item stat modifiers in the item form, and split Overview tabs (general, story, credits, outcome).

### 9. Infrastructure & Providers

* **Python 3.13** across backend, Docker, and CI (`#141`).
* **OpenCode Zen** built-in LLM provider (`#168`) and **Lumigen MCP** image provider.
* **Per-pass LLM request timeouts** for every provider, including custom endpoints (`#234`).
* New `poetry run taleweaver-dev` command with auto-reload and custom library builder CLI.
* Frontend ESLint v10 flat config, `vue-tsc` v3, Vite 8.4.4.

---

## Upgrade Notes

* **Database:** Multiple new Alembic migrations (regions, cut-scenes, TaleClash tables, music playlists, MCP/OAuth, user characters, content ratings, `features`, GM summary, status effects). Run `poetry run alembic upgrade head` (or use `scripts/docker-update.sh` / `.ps1`).
* **Python version:** Requires **Python 3.13** (`#141`).
* **TaleClash:** Enabled by default as an experimental feature; admins can toggle it off under **Admin → Experimental**.
* **Licenses:** Source code remains **MIT**; adventure content is **CC-BY-NC 4.0**; built-in TaleClash Core cards and starter decks are **CC BY 4.0** (`© 2026 by Jean Schmitz`).

---

## Verification

* Milestone 1 (**Phase T: Token budget and feature modules**) is **8/8 closed** (`#181`–`#188`).
* Dependabot alert `#175` (Pillow `ImageMath` — unused in this repo, no patched release yet) reviewed and dismissed as `not_used`.
