# TaleWeaver Agent Guidelines

Welcome to the TaleWeaver workspace! This file is the entry point for every coding agent (Claude Code, Copilot, Antigravity, Codex, Cursor, ...) and for human developers. It uses progressive disclosure: core rules here, detailed rules and on-demand skills under `.claude/`.

> [!IMPORTANT]
> **Rules and skills live in `.claude/`** (`.claude/rules/` and `.claude/skills/`). This is the single source of truth for every agent. Claude Code loads them automatically. Other agents (Copilot, Antigravity, Codex, Cursor, ...) must read the matching file from `.claude/` themselves when a rule or skill below applies.

> [!IMPORTANT]
> **Language Rule**: All texts, UI labels, buttons, tooltips, documentation, comments, and agent communications must be kept strictly in **English** until the user explicitly specifies otherwise.

---

## Core Engineering Rules

1. **Clean Code & Modularity (No Monster Files)**:
   - Target module size is **< 400 lines** (max warning threshold: 600 lines).
   - **Never dump new features or monolithic code directly into existing oversized files** (`editor.py`, `turn_manager.py`, `templates.py`, `turn_interactions.py`, `llm_router.py`, etc.).
   - Extract domain logic, database operations, or state handlers into separate service modules, subpackages, or helper classes.

2. **Control Flow Complexity & Flat Nesting**:
   - **Maximum nesting depth of 2.** Invert `if` checks and use **Guard Clauses / Early Returns** (`if not condition: return/raise`) to keep execution linear.
   - Combine simple conditions (`SIM102`) and replace long `if/elif` ladders with dispatch dictionaries, strategy handlers, or `match / case`.
   - Never write single-line compound statements (`if x: return y` - `E701`).

3. **Mandatory Linter & Security Protocol**:
   - Before completing ANY task, agents **must** run:
     ```bash
     poetry run ruff check <modified_files>
     poetry run ruff format --check <modified_files>
     ```
   - Ensure **zero errors** before concluding.
   - Never suppress complexity (`C901`, `PLR0912`, `PLR0915`) or security (`S`) warnings with `# noqa`; refactor the code instead.
   - Full check / fix command: `poetry run python scripts/lint.py --fix`. Staged files only: `poetry run python scripts/lint.py --staged`.
   - A Git pre-commit hook (`.githooks/pre-commit`) runs Ruff on all staged Python files before each commit.
   - Pull requests into `main` can only be merged when CI passes: Ruff over the whole backend (`poetry run python scripts/lint.py`), mypy on the strict packages (`poetry run mypy`, list in `pyproject.toml`), the full pytest suite, and in `frontend/` `npm run lint:check` (Workbench UI check + ESLint without warnings), `npm run typecheck` (vue-tsc), the tests and the build. Before pushing, run the affected tests yourself with `poetry run python scripts/run_tests.py affected` (or a suite with `run <suite>`, see [docs/testing.md](docs/testing.md)); the pre-push hook does this only when `TW_PRE_PUSH_TESTS=1` is set. New test files must be added to a suite in `tests/suites.toml`.

4. **Documentation Stays in Sync (Mandatory)**:
   - Every change to user-facing behavior, syntax, settings, APIs, scripting functions or file formats **must update the affected documentation in the same task**. A task is not finished while its docs are outdated.
   - Check and update, where affected: `docs/` (e.g. `world-builder-syntax.md`, `world-builder-blueprint-manual.md`, `scripting_engine.md`), `README.md`, in-app help texts (info popovers, tooltips, placeholders), `.claude/skills/` and `.claude/rules/`.
   - **In-app Player Guide (mandatory)**: player-facing documentation lives in `frontend/src/content/help/*.md` (see `docs/specs/in_app_help.md`). Every change to visible gameplay behavior, controls, keyboard shortcuts, chat commands, settings, models/API keys, Auto-Play or TaleClash **must update the affected help article in the same task** — and refresh its screenshot in `frontend/public/help/` when the UI changed. Add new topics as new articles with valid frontmatter, `related` slugs and context tags. Verify with `cd frontend && node --test tests/helpContent.test.mjs` (the test validates frontmatter, links, contexts and screenshots). A task is not finished while the Player Guide describes outdated behavior.
   - Keep the examples in the docs working: a documented blueprint, script or command must match the current code. Run examples through the real validator where one exists (e.g. `backend.engine.blueprint.analyze_blueprint` for Story Idea blueprints).
   - New features get a docs entry. Removed or renamed features are removed or renamed in the docs too, with no stale references left behind.
   - Documentation is written **in English only**, regardless of the language used in the conversation.
   - In the final summary, list the docs that were updated, or state explicitly that none were affected.
   - **Scripting API & Editor Autocomplete Sync**: When scripting functions, methods, proxy properties or namespaces are added, modified or documented in `backend/engine/scripting/` or `docs/scripting_engine.md`, update both `docs/scripting_engine.md` and the frontend Script Editor autocomplete registry (`frontend/src/utils/twScriptApiDefinitions.ts`) in the same task to keep editor IntelliSense in sync.

5. **Engine Change Propagation (Mandatory)**:
   - A change to the engine (item types, entity or manifest fields, triggers/hooks, container/switch mechanics, sequence or progression logic, scripting API) is **not finished** until every place that generates, imports, validates or documents that feature is updated in the same task. Engine support alone is useless if the World-Builder cannot generate it.
   - **Find the consumers**: grep for an existing sibling of the feature (e.g. `on_items_added` when adding a container hook, `SWITCH` when adding an item type). Every hit outside the engine is a candidate that must be checked.
   - Work through this checklist and report each item in the final summary as *updated* or *not affected*:
     1. **World generation (LLM)**: the schemas in `backend/engine/world/` (`world_schemas.py`, `world_object_schema.py`, `switch_schemas.py`). They use `extra="forbid"`, so every field the manifest applier reads must exist there, or generation fails or loses the data. Also the prompts: `backend/core/prompts.py` (`WORLD_GENERATION_SYSTEM_PROMPT`), `backend/engine/world/world_scripting_prompt.py` (trigger catalogue, `TW_API_REFERENCE`, examples) and `backend/engine/world/world_prompt_builder.py`.
     2. **Blueprint / Story Idea**: `backend/engine/blueprint/` (`field_specs.py` keys, `parser.py` kind aliases and implied types, `converters.py`, `prompt.py`).
     3. **Manifest import/export**: `backend/engine/manifest_apply/` and `backend/engine/adventures/adventure_exporter.py`. An export/import round trip must keep the field.
     4. **Editor World-Builder / AI fix**: `backend/core/world_builder_prompts.py`, `backend/core/validators_prompts.py` (`FIX_PATCH_FIELD_RULES`) and `backend/api/routes/adventures/editing/ai_fix_*.py` (field allowlists such as `OBJECT_SCRIPT_FIELDS`).
     5. **Validators**: `backend/core/world_validation/` and `backend/core/script_validator.py` (every new `*_script` field must be syntax-checked).
     6. **Docs and skills**: `docs/world-builder-syntax.md`, `docs/world-builder-blueprint-manual.md`, `docs/scripting_engine.md` and the affected `.claude/skills/*/SKILL.md` (especially `taleweaver-adventure-concept-creator` and `taleweaver-adventure-editor`). Then rebuild the bundled skill docs with `poetry run python scripts/bundle_skill.py` and confirm `poetry run python scripts/bundle_skill.py --check` passes.
     7. **Editor autocomplete**: `frontend/src/utils/twScriptApiDefinitions.ts` for scripting API changes (see rule 4).
     8. **Tests**: add a test that the feature survives the whole path (generation schema → manifest applier, and blueprint key → parsed field), then run `tests/test_world_*.py`, `tests/test_world_builder_*.py` and the tests of the touched engine area.

6. **Server-Side Image Generation Only**:
   - Always generate adventure visuals (covers, scenes, NPCs, objects, protagonist portraits, cut-scene slides, and world map tiles) through TaleWeaver's server-side `MediaEngine` / editor endpoints (e.g. `POST /{template_id}/editor/cutscenes/image`, `scripts/adventure_api.py visuals`).
   - **Never** use external or built-in agent image tools (such as the `image-generator` subagent) as a substitute.
   - **Settings lookup**: `t2i_settings` and `encrypted_api_keys` are stored globally on `ServerSettings` (`backend/models/server_settings.py`), not on `User` rows. When calling `MediaEngine` from a script outside FastAPI `get_current_user`, call `await apply_global_settings(db, user)` (`backend/core/global_settings.py`) before reading `user.t2i_settings` or `user.encrypted_api_keys`.
   - If `t2i_settings` or API keys are still not configured after applying global settings, stop and inform the user instead of falling back to an external generator.

7. **UI Changes Include Mobile (Mandatory)**:
   - Every visible frontend change must also work on phones, upright and sideways, and with touch input. Check it at 360 x 700 px before concluding and report the sizes you checked. Rules: [mobile-ui.md](.claude/rules/mobile-ui.md).

---

## 1. Workspace Rules (`.claude/rules/`)

Specific project rules are located in `.claude/rules/` and triggered contextually to optimize context usage:

* [architecture.md](.claude/rules/architecture.md) (`trigger: model_decision`) — Complete architectural breakdown of the Game Turn Loop (Pass 1, Pass 1.5, Pass 2), World Manifest (`adventure.adv`/`.adz`), state mutations, and scripting engine.
* [typescript.md](.claude/rules/typescript.md) (`trigger: glob`, `**/*.ts, **/*.tsx`) — TypeScript code formatting, naming conventions, and strict typing.
* [frontend-ui.md](.claude/rules/frontend-ui.md) (`trigger: glob`, `frontend/src/**/*.vue, *.css`) — Workbench UI rules for Admin, Editor/World-Builder, creation and setup wizard: design tokens, shared `Ui*` components, layout, one save model, feedback. Concept: [docs/specs/workbench_ui.md](docs/specs/workbench_ui.md).
* [mobile-ui.md](.claude/rules/mobile-ui.md) (`trigger: glob`, `frontend/src/**/*.vue, *.css`) — Every visible UI change must also work on phones (reference Samsung S23): breakpoints, touch input, and the screen sizes to check before finishing.
* [python.md](.claude/rules/python.md) (`trigger: glob`, `**/*.py`) — Python conventions, type hinting, error handling, and Alembic migrations.
* [testing.md](.claude/rules/testing.md) (`trigger: glob`, `tests/**/*.py`) — AAA pattern, mocking requirements, and mandatory adventure lifecycle verification.
* [gameplay-guardrails.md](.claude/rules/gameplay-guardrails.md) (`trigger: model_decision`) — No language-keyword gating, server-side visibility authority, fail-safe behavior, and state-based Pass 1.5 enforcement.
* [gm-context.md](.claude/rules/gm-context.md) (`trigger: model_decision`) — What the Game Master may know: premise, active chapter with its GM brief, region and scene; never the story text (`original_prompt`), the whole plot or later chapters.
* [security.md](.claude/rules/security.md) (`trigger: model_decision`) — Path traversal prevention (CWE-22) and secure filesystem handling.
* [ai-image-provenance.md](.claude/rules/ai-image-provenance.md) (`trigger: model_decision`) — Mandatory IPTC XMP `trainedAlgorithmicMedia` provenance metadata for newly added AI-generated raster images (frontend, default adventures, and backend media paths).
* [taleclash-rules.md](.claude/rules/taleclash-rules.md) (`trigger: glob`, `backend/engine/cards/**/*.py,frontend/src/content/taleclash_rules.md`) — Keep the compact player-facing Markdown rules (`frontend/src/content/taleclash_rules.md`) shown in the TaleClash lobby **Rules** tab strictly in sync with engine rules.

---

## 2. On-Demand Skills (`.claude/skills/`)

Each skill is a folder with a `SKILL.md` entry file. Read it before doing the task it covers.

* [taleweaver-inspector](.claude/skills/taleweaver-inspector/SKILL.md) — Inspect database state, session inventories, entity overrides, and manifests via `python scripts/inspect_state.py`.
* [taleweaver-adventure-concept-creator](.claude/skills/taleweaver-adventure-concept-creator/SKILL.md) — Generates structured adventure concepts using sequence, scene, and entity tags.
* [taleweaver-dev-tools](.claude/skills/taleweaver-dev-tools/SKILL.md) — Developer toolkit for admin credential resets, security keys, and thumbnail regeneration.
* [taleweaver-adventure-editor](.claude/skills/taleweaver-adventure-editor/SKILL.md) — Modify an existing adventure in the DB (scenes, exits, entities, scripts, init script) via JSON change sets and `python scripts/edit_adventure.py` (dry run by default).
* [taleweaver-adventure-builder](.claude/skills/taleweaver-adventure-builder/SKILL.md) — Build and import a complete adventure (manifest, scripts, validation, and visuals) from a blueprint directly against a running TaleWeaver server via `python scripts/adventure_api.py`.
* [taleweaver-card-creator](.claude/skills/taleweaver-card-creator/SKILL.md) — Design Talewyrd cards and decks in one JSON source, check and play-test them, and pack them as `.cardz` / `.deckz` via `python scripts/card_workshop.py`.
* [taleweaver-telemetry](.claude/skills/taleweaver-telemetry/SKILL.md) — LLM telemetry, latency percentiles (p50/p90/p95), and token analysis.
* [taleweaver-music-prompts](.claude/skills/taleweaver-music-prompts/SKILL.md) — Generate Suno and Stable Audio music prompts for an adventure's main track, chapters, cutscenes, or scenes from the DB.
* [taleweaver-content-audit](.claude/skills/taleweaver-content-audit/SKILL.md) — Audit adventures (local repo, `.adv`/`.adz`, or live via MCP) for `age_rating` accuracy, `content_warnings`, PG-13 policy compliance, and GM guardrails.
* [taleweaver-commit-message](.claude/skills/taleweaver-commit-message/SKILL.md) — Write a Conventional Commits message (project scopes, why + behavior, migration and breaking-change notes) for the current changes, or split mixed changes into several commits.

---

## 3. Workflows & Diagrams

Mermaid diagrams of the internal processes:

* **Adventure Generation:** [adventure_generation.mermaid](docs/diagrams/adventure_generation.mermaid) | [Activity Diagram](docs/diagrams/adventure_generation_activity.mermaid) — How worlds are created.
* **Adventure Import/Export:** [adventure_import.mermaid](docs/diagrams/adventure_import.mermaid) | [adventure_export.mermaid](docs/diagrams/adventure_export.mermaid) — `.adz` and `.adv` portability.
* **Game Session Loop:** [game_session_loop.mermaid](docs/diagrams/game_session_loop.mermaid) | [Activity Diagram](docs/diagrams/game_session_loop_activity.mermaid) — A single chat turn from user input to GM response.
* **Data Formats:** [Adventure Format Specification](docs/specs/adventure_format.md) — Structure of `.adv` and `.adz` files.

---

## 4. Agent-Friendly Command Execution

To prevent terminal commands from hanging or consuming excessive tokens:

* **Avoid Terminal Pagers:** Always run Git commands with `--no-pager` (e.g. `git --no-pager diff`, `git --no-pager log -n 5`).
* **Prevent Token Flooding:** Never dump huge files directly to terminal output; use `head -n 50 <file>` or targeted views.
