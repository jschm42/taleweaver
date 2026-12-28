# TaleWeaver MCP Server Specification

## 1. Goals & Scope

Expose TaleWeaver's adventure library, runtime session diagnostics, adventure authoring, and generation pipelines over the **Model Context Protocol (MCP)** so external AI agents (Claude Code, Claude Desktop, Cursor, Antigravity, Codex, etc.) can work against a running TaleWeaver instance remotely without direct database access, local CLI scripts, or stale bundled documentation.

### Core Principles
- **Single source of truth**: Reuse TaleWeaver's backend services (`change_set.py`, `WorldGenerator`, `MediaEngine`, `analyze_blueprint`, `validate_adventure`) rather than invoking CLI scripts via subprocesses.
- **Full parity with existing scripts & skills**: Cover the capabilities of `inspect_state.py`, `edit_adventure.py`, `adventure_api.py`, `analyze_llm_latency.py`, and the workflows of `taleweaver-adventure-concept-creator` and `taleweaver-music-prompts`.
- **Secure by default**: The MCP endpoint is disabled until explicitly enabled by an admin. Authentication uses revocable bearer tokens stored as SHA-256 hashes, with granular server-level and optional per-token feature scoping enforced server-side.
- **Modular architecture**: Organize the MCP layer into focused modules under `backend/mcp/` (< 400 lines per module) backed by shared service modules.

---

## 2. Transport & Runtime Architecture

The MCP server runs embedded inside the existing FastAPI application (`backend/main.py`) as a native stateless **Streamable HTTP JSON-RPC 2.0** endpoint at `/mcp`. It implements protocol revision `2026-07-28` and still accepts legacy `initialize` clients (`2025-11-25` and earlier). `POST /mcp` carries every request; `GET /mcp` and `DELETE /mcp` return `405` because the standalone SSE stream and protocol-level sessions were removed.

- **Endpoint URL**: `https://<taleweaver-host>/mcp` (or `http://localhost:8000/mcp` in local dev).
- **Embedded lifecycle**: Shares `AsyncSessionLocal`, `ServerSettings`, background job runners, `MediaEngine`, and `WorldGenerator`. Admin updates to settings, feature toggles, or token revocations take effect immediately without a restart.
- **Reverse proxy & routing**:
  - `backend/main.py`: Exclude `/mcp` (and `/mcp/*`) from the SPA catch-all route and allow `MCP-Protocol-Version` / `Mcp-Session-Id` CORS headers.
  - `nginx/nginx.conf`: Dedicated `location /mcp` block with `proxy_buffering off;` and `proxy_read_timeout 600s;` so Streamable HTTP responses work cleanly behind TLS.

---

## 3. Feature Groups & Capabilities

Every MCP tool, resource, and prompt belongs to one of six feature groups. Disabled groups are hidden from discovery (`tools/list`, `resources/list`) and rejected server-side on execution (`tools/call`).

### 3.1 `read_adventures` — Library & Adventure Inspection
Covers `taleweaver-inspector` (`list-adventures`, `list-disk-adventures`, `show-adventure`, `dump-manifest`), `edit_adventure.py` (`summary`, `export`, `ops`), and the online library catalog:
- `list_adventures`: List adventure templates in the database.
- `list_library_catalog`: Browse the online library catalog of one library source (`source_id`: `official` or `server:<id>`; empty = default; the result lists `online_sources`), available updates, and `.adv`/`.adz` files on disk (`adventures/`, `data/imports/`).
- `get_adventure_summary`: Compact ID index of scenes, exits (`FROM->TO`), NPCs, objects, scripts, status effects, quests, sections, and init script line count.
- `get_adventure_details`: Full or filtered editor payload (`scenes`, `exits`, `npcs`, `objects`, `quests`, `awards`, `scripts`, `status_effects`, `cutscenes`, `audio_tracks`, `sections`, or a single scene slice with neighbors).
- `export_adventure_manifest`: Export the `.adv` JSON manifest (Format `1.7.0`).
- `list_change_set_operations`: Inspect schemas and allowed fields for all change-set operations.

### 3.2 `read_sessions` — Session State & Gameplay Inspection
Covers `taleweaver-inspector` (`list-sessions`, `show-session`) and session integrity checks. Game sessions remain **strictly read-only** over MCP (automated play stays with the built-in Play-Agent):
- `list_sessions`: List active and recent game sessions (filterable by adventure, user, limit).
- `get_session_state`: Full or focused runtime state (avatar stats, enriched `avatar.status_effects` with tick/expiration fields, inventory/equipment, current scene, `elapsed_ticks`, `entity_states` overrides, `exit_states`, quests, flags/vars, active conditions, pending region expansions).
- `get_session_chat`: Paginated dialogue history (User, Assistant, System turns).
- `get_session_checkpoints`: List saved checkpoints (Chronicles Timeline) for a session.
- `check_session_integrity`: Run item/inventory integrity checks.

### 3.3 `edit_adventures` — Authoring, Validation & Import
Covers `taleweaver-adventure-editor` (`edit_adventure.py`), `adventure_api.py` (`import`, `validate`, `validate-blueprint`), cutscenes, and audio track metadata:
- `validate_blueprint`: Run `analyze_blueprint` on a tagged Story Idea / Markdown blueprint.
- `validate_adventure`: Run structural validation (`validate_adventure`) on an existing template (`include_ai=true` also requires `generate_adventures`).
- `apply_adventure_changes`: Execute a transactional change set (including `set_status_effect`, `delete_status_effect`, and consumable `apply_status_effects` / `cure_*` fields) via `apply_change_set` + `DeferredCommitSession`. Defaults to `commit=false` (dry run) and reports only newly introduced validation findings; new `error` findings block commit unless `allow_errors=true`. For CWE-22 safety, `{"$file": ...}` disk reads are disabled over MCP (script code is passed inline).
- `import_adventure_manifest`: Import a `.adv` JSON manifest (or install `library_id` from the library source `library_source_id`, or from disk) with optional post-import validation.
- `manage_cutscenes`: Read or update an adventure's `cutscenes` definitions.
- `manage_audio_tracks`: List, create, update, or delete `audio_tracks` (including Suno/Stable Audio prompts) and assign scene tracks or `title_track_id`.
- `delete_adventure`: Delete an entire adventure template. **Requires both `edit_adventures` and the separate `allow_destructive` toggle** (off by default). Scene/entity deletes inside change sets remain under `edit_adventures`.

### 3.4 `generate_adventures` — LLM World & Region Generation
Covers Portal World-Builder generation, Region Builder, story suggestions, and AI validation/fixes (gated separately because it consumes LLM quota):
- `suggest_story_idea`: Generate or refine a title and story idea.
- `generate_adventure`: Start asynchronous World-Builder generation from a Story Idea or Blueprint; returns `template_id` and `session_id`.
- `get_generation_status`: Poll creation progress (`is_ready`, `creation_status`) and retrieve generation logs.
- `cancel_generation`: Cancel an active generation job.
- `generate_region`: Build a planned world section / region via the Region Builder and poll status.
- `ai_validate_and_suggest_fixes`: Run AI logic validation and/or generate reviewable AI fix proposals.

### 3.5 `generate_media` — Visuals & Audio Rendering
Covers `adventure_api.py` (`visuals`, `upload-visual`), cutscene slide images, audio rendering, and thumbnail generation. Always uses TaleWeaver's server-side `MediaEngine` and audio pipeline with `apply_global_settings(db, user)`:
- `generate_visual`: Generate or regenerate a single visual (`cover`, `protagonist`, `scene`, `npc`, `object`, `cutscene_slide`).
- `generate_adventure_visuals`: Batch-generate missing or selected visuals (async by default).
- `get_visual_job_status`: Poll progress and per-target results of a `generate_adventure_visuals` job.
- `upload_visual`: Upload a validated image (base64 + MIME type) to a visual target.
- `render_audio_track`: Trigger server-side audio rendering (`Lyria` or `ComfyUI`).
- `get_audio_job_status`: Poll status of a `render_audio_track` background job.
- `regenerate_thumbnails`: Generate missing web thumbnails in `data/adventures/library/`.

### 3.6 `play_adventures` — Gameplay & Playtesting
Disabled by default. Allows MCP clients (such as QA playtest agents) to play adventures directly against the running server without a browser:
- `get_player_view` (under `read_sessions`, read-only): Return the player-visible scene, exits (no lock codes; `closed` tells why a way is closed and when it opens), entities, sheet, combat snapshot, pending dialog, known map, and recent chat.
- `start_game_session`: Start a new session for an adventure template and return `session_id` and initial player view.
- `play_turn`: Execute one turn or player command (`/go`, `/travel`, `/unlock`, `/open`, `/take`, `/use`, `/say`, free text), returning narration, system notes, error events, world diff, and updated player view.
- `answer_dialog_choice`: Resolve an open `tw.dialog.choose` dialog by `dialog_id` and 0-based option index.
- `run_play_agent_turn`: Run one step of the built-in Play-Agent with optional instruction, personality, or dialogue level overrides.

### 3.7 `diagnostics` — System Health & LLM Telemetry
Covers `inspect_state.py db-status` and `taleweaver-telemetry` (`scripts/analyze_llm_latency.py`):
- `get_db_status`: SQLite journal mode, DB/WAL/SHM sizes, table record counts, and `data/` storage usage.
- `get_llm_telemetry`: Pipeline and request/response latency percentiles (`min`, `p50`, `p90`, `p95`, `max`, `avg`), supporting `since_minutes` and `split_ts`.

### 3.7 MCP Resources & Prompts
When `read_adventures` is enabled, live resources replace static bundled docs:
- `taleweaver://docs/world-builder-syntax`
- `taleweaver://docs/blueprint-manual`
- `taleweaver://docs/scripting-engine`
- `taleweaver://docs/adventure-format`
- `taleweaver://catalogs/styles`, `taleweaver://catalogs/tones`, `taleweaver://catalogs/narrator-voices`
- `taleweaver://adventures/{template_id}/summary` and `taleweaver://sessions/{session_id}/state`

Workflow prompts (`create_adventure_blueprint`, `edit_adventure_safely`, `craft_music_prompts`, `diagnose_session`) encode the guardrails and formatting checklists from the `.claude/skills/` guides.

### 3.8 Explicitly Excluded Operations
Host and repository dev-tools are **never** exposed over MCP:
- `generate_keys.py` / `.env` secret management
- `reset_admin.py` (credential/password resets)
- `freeze_catalogs.py`, `convert_assets.py`, `bundle_skill.py`
- Raw SQL execution or arbitrary host filesystem access

---

## 4. Security, Authentication & Data Model

### 4.1 Server Settings (`ServerSettings.mcp_settings`)
Stored as JSON in `server_settings.mcp_settings`:

```json
{
  "enabled": false,
  "features": {
    "read_adventures": true,
    "read_sessions": true,
    "edit_adventures": false,
    "generate_adventures": false,
    "generate_media": false,
    "play_adventures": false,
    "diagnostics": true
  },
  "allow_destructive": false,
  "allow_cross_user_access": false
}
```

- **`enabled`**: Master switch (`false` by default). When `false`, `/mcp` rejects all requests.
- **`allow_destructive`**: Required in addition to `edit_adventures` for deleting entire adventure templates (`false` by default).
- **`allow_cross_user_access`**: When `false`, tokens only access adventures/sessions owned by their bound `user_id`. When `true`, admin-bound tokens may inspect across all users.

### 4.2 Access Tokens (`mcp_tokens` Table)
- Columns: `id` (UUID7 PK), `name`, `token_prefix` (display prefix e.g. `tw_mcp_...`), `token_hash` (unique indexed SHA-256 hex digest), `user_id` (FK `users.id`), `allowed_features` (nullable JSON list — `null` inherits server toggles; non-null narrows to a subset), `created_by_user_id` (FK `users.id`), `created_at`, `updated_at`, `expires_at`, `last_used_at`, `revoked_at`.
- Raw secret (`tw_mcp_<32-byte urlsafe token>`) is returned **once** upon creation and never persisted in plaintext.
- Effective permissions on every request:
  `server.enabled AND feature in server_enabled_features AND (token.allowed_features is None OR feature in token.allowed_features)`.
- Every MCP execution loads the acting `User` and calls `await apply_global_settings(db, acting_user)` so server-wide keys and model/media settings apply consistently.
- Every tool call emits a structured audit log entry (`token_id`, `token_name`, `user_id`, `tool_name`, `target_id`, `outcome`, `duration_ms`).

### 4.3 Admin REST Endpoints (`/api/settings/mcp`)
Protected by `get_current_admin`:
- `GET /api/settings/mcp` — load normalized MCP settings + `endpoint_path`.
- `POST /api/settings/mcp` — save MCP endpoint, feature toggles, and safety options.
- `GET /api/settings/mcp/tokens` — list tokens with status (`active`, `expired`, `revoked`), bound user, and scopes (never hashes or secrets).
- `POST /api/settings/mcp/tokens` — create a new token and return `{ token, plain_token }` once.
- `DELETE /api/settings/mcp/tokens/{token_id}` — revoke a token immediately.

### 4.4 Protocol Revision 2026-07-28
- Modern requests declare the version in `_meta["io.modelcontextprotocol/protocolVersion"]`, `MCP-Protocol-Version`, and mirrored `Mcp-Method` / `Mcp-Name` headers.
- Header/body or version mismatches return HTTP `400` with JSON-RPC `-32020`; unsupported versions return `400` with `-32022` and `data.supported`.
- `server/discover` advertises supported versions, capabilities, and server identity. All modern results carry `resultType` and `_meta["io.modelcontextprotocol/serverInfo"]`; cacheable results include `ttlMs` and `cacheScope`.
- `ping`, per-request SSE streams for ordinary calls, `resources/subscribe`, and protocol-level sessions are removed in modern mode; legacy clients retain the older behavior through `initialize`.
- `subscriptions/listen` streams are bounded: each stream ends after a maximum lifetime (clients reconnect), sends periodic keep-alives, and a per-user cap limits concurrent open streams.

### 4.5 OAuth/OIDC Authentication
- `ServerSettings.auth_settings` holds password-login policy, external OIDC login settings, and MCP OAuth settings. Administrators manage it through `/api/settings/auth`.
- `GET /.well-known/oauth-protected-resource` is served whenever internal or external MCP OAuth is enabled and advertises the built-in issuer, the configured external issuer, or both (deduplicated, and only once the external issuer *and* audience are set, matching `external_oauth_config`); it returns `404` when neither is enabled, and it lists only `mcp:read`/`mcp:write` for external-only setups.
- `GET /.well-known/oauth-authorization-server`, `GET /.well-known/openid-configuration`, `GET /oauth/jwks`, `GET /oauth/userinfo`, `POST /oauth/register`, `GET /oauth/authorize`, `POST /oauth/token`, `GET /api/oauth/authorize/pending/{id}`, `POST /api/oauth/authorize/decision`, `GET /api/auth/oidc/login`, `GET /api/auth/oidc/callback`, and `POST /api/auth/oidc/exchange` implement the flows.
- Internal OAuth endpoints are served only when `mcp_oauth.internal_enabled` is true. `GET /oauth/authorize` validates the client, redirect URI, PKCE, and scopes and then redirects to the SPA consent page; the authenticated app-facing pending/decision endpoints bind the request to the current user and require a server-side CSRF token.
- Internal OAuth access and ID tokens are persistent-key RS256 JWTs published through `/oauth/jwks`; access tokens remain revocable through `oauth_tokens`.
- Dynamic client registration is opt-in and validated against `application_type` and safe redirect URIs. Redirect URIs may use private-use schemes for native apps, including reverse-DNS names such as `io.github.jschm42.taleweaver:/oauth/callback`, and self-hosted HTTPS hosts; dangerous schemes are rejected. Public HTTPS Client ID Metadata Documents are supported as an alternative to registered clients, with SSRF protections: HTTPS only, no redirects, streamed size limit, async public-address resolution, and connection pinning to the validated address so DNS rebinding cannot reach a private host.
- External OIDC login uses auto-discovery, PKCE S256, confidential clients, and verified ID-token signatures. It links `iss`/`sub` through `external_identities`; the callback redirects with a short-lived, single-use, browser-bound code exchanged by the frontend, never an app JWT in the URL fragment. Redirect targets are same-origin relative paths and reject control characters, backslashes, and encoded separators. Provisioned accounts start inactive unless `oidc.auto_approve_users` is enabled, so they join the same admin approval queue as self-registration; provider errors and invalid ID tokens redirect to `/login?auth_error=...` instead of surfacing as 500/422 responses. Orphaned `external_identities` rows (SQLite does not enforce `ON DELETE CASCADE`) are removed and re-provisioned on the next login instead of colliding with the unique constraint.
- MCP bearer validation accepts static tokens, internal OAuth JWTs, and external issuer JWTs. External MCP JWT validation requires audience, verifies JWKS signatures, optionally requires `mcp_oauth.external_client_id` to match `azp`/`client_id`, and only auto-provisions users when explicitly enabled. OAuth scope enforcement is fail-closed: tokens without recognized `mcp:*` scope get read-only MCP access at most. Deactivated users are rejected for static tokens, internal OAuth tokens, refresh-token rotation, and `/oauth/userinfo`.
- `PUBLIC_BASE_URL` can be configured so OAuth/OIDC metadata, issuer/resource identifiers, bearer challenges, browser origin checks, and redirect URLs use the externally visible origin behind a reverse proxy.
- `disable_password_login` covers `POST /api/auth/token`, `/auth/register`, `/auth/recover`, and `/auth/reset-password`, and is refused unless an active admin already has a linked SSO identity.
- `subscriptions/listen` is rejected inside JSON-RPC batches, and its per-user slot is reserved only when the SSE response is created, so a discarded response cannot leak a slot.

---

## 5. Admin Console UI

Located under **System → MCP Server** (`?section=mcp`) in `AdminView.vue`:
1. **Endpoint card**: Master `Enable MCP endpoint` toggle, read-only endpoint URL with copy action, and a collapsed `UiDisclosure` containing a copy-ready client configuration snippet.
2. **Features & safety card**: Six feature group toggles (with quota badges on LLM/media generation) plus a collapsed `UiDisclosure` for `Allow destructive deletes` and `Allow cross-user inspection`. Saved via a single `UiSaveBar` (`useDraft`).
3. **Access tokens card**: Token list with status badges, bound user, scope summary, expiration/last-used metadata, revoke confirmation (`useConfirm({ danger: true })`), `McpTokenCreateModal` (name, acting user, expiration, inherit vs. custom scope with Read-only preset), and `McpTokenRevealModal` (one-time copy dialog).

---

## 6. Phased Implementation Roadmap

- **Phase 1 — Settings, Tokens & Admin UI** *(Done)*
  - `ServerSettings.mcp_settings` + `McpToken` model & Alembic migration.
  - `backend/core/mcp_settings.py` + `backend/api/routes/mcp_settings_api.py`.
  - Admin Console `McpSection.vue`, token modals, navigation entry, tests, and UI checks.
- **Phase 2 — MCP Core, Auth, Read Tools, Diagnostics & Resources** *(Done)*
  - Native embedded Streamable HTTP `/mcp` router mounted in `backend/main.py` and `nginx/nginx.conf`.
  - Extracted shared `inspection_service.py`, `session_inspection_service.py`, and `telemetry_service.py`.
  - Implemented `read_adventures`, `read_sessions`, `diagnostics`, live MCP Resources, and Prompts.
- **Phase 3 — Adventure Editing, Validation & Import** *(Done)*
  - Implemented `validate_blueprint`, `validate_adventure`, `apply_adventure_changes` (dry-run default, no `$file`), `import_adventure_manifest`, `manage_cutscenes`, `manage_audio_tracks`, `delete_adventure`.
- **Phase 4 — Generation & Media Pipelines** *(Done)*
  - Implemented `suggest_story_idea`, `generate_adventure`, `get_generation_status`, `cancel_generation`, `generate_region`, `ai_validate_and_suggest_fixes`, `generate_visual`, `generate_adventure_visuals`, `get_visual_job_status`, `upload_visual`, `render_audio_track`, `get_audio_job_status`, `regenerate_thumbnails`.
- **Phase 5 — User Docs & End-to-End Verification** *(Done)*
  - Added user-facing MCP setup & reference guide ([docs/mcp-server.md](../mcp-server.md)) and linked it in `README.md`.
  - Added full-lifecycle end-to-end integration tests (`tests/test_mcp_e2e.py`).
