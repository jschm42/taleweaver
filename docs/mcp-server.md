# TaleWeaver MCP Server

TaleWeaver embeds a stateless **Streamable HTTP [Model Context Protocol (MCP)](https://modelcontextprotocol.io/)** server directly at `/mcp` inside the FastAPI backend. External AI coding assistants and agents — such as Claude Code, Claude Desktop, Cursor, Antigravity, or Codex — can inspect your adventure library and game sessions, author or import templates safely, and trigger world or media generation without touching the SQLite database directly or maintaining separate CLI scripts.

> [!NOTE]
> The MCP endpoint is **disabled by default** (`enabled: false`). Requests to `/mcp` return `503 Service Unavailable` until an administrator enables it and configures at least one accepted bearer credential: a legacy static token, an internal OAuth access token, or an external OAuth/OIDC JWT.

---

## Quick Start

1. Open **Admin → System → MCP Server** (`?section=mcp`).
2. Turn on **Enable MCP endpoint**, select the feature groups you want external agents to access, and click **Save** in the bottom save bar.
3. Click **Create token**, give it a clear label (for example `Claude Code Laptop`), pick the acting TaleWeaver user account, optionally restrict its scope (such as the **Read-only** preset) or set an expiration, and create the token.
4. Copy the raw `tw_mcp_...` bearer secret from the reveal modal — it is shown **only once** and stored server-side as a SHA-256 hash.
5. Expand **Client configuration snippet** in the **Endpoint** card to copy a ready-to-use JSON block prefilled with your server's URL.

Changes to MCP settings, feature toggles, and token revocations take effect on the next request with no server restart required.

---

## Connecting MCP Clients

TaleWeaver implements **Streamable HTTP JSON-RPC 2.0** with protocol revision `2026-07-28` support and legacy compatibility for `2025-11-25` and earlier. All JSON-RPC messages are sent with `POST /mcp`; the standalone GET stream and protocol-level DELETE session endpoint return `405 Method Not Allowed`.

Modern requests carry the version in both `_meta["io.modelcontextprotocol/protocolVersion"]` and the `MCP-Protocol-Version` header, plus `Mcp-Method` and, where applicable, `Mcp-Name` headers. A mismatch returns `400 Bad Request` with JSON-RPC error `-32020`; an unsupported version returns `400` with `-32022` and the list of supported versions. Results include `resultType`, server identity in `_meta["io.modelcontextprotocol/serverInfo"]`, and cache hints (`ttlMs`, `cacheScope`) on cacheable list/read results. Clients may call `server/discover` to learn supported versions and capabilities before making other requests.

### Generic Streamable HTTP Configuration

Use this structure in MCP clients that accept an `mcpServers` JSON config (replace the URL and token with your own):

```json
{
  "mcpServers": {
    "taleweaver": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "Authorization": "Bearer tw_mcp_<your-token>"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add --transport http taleweaver http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer tw_mcp_<your-token>"
```

### Docker & Reverse Proxy (HTTPS)

The bundled [`nginx/nginx.conf`](../nginx/nginx.conf) already routes `/mcp` with `proxy_buffering off;` and a `600s` read timeout. Point your client at `https://<your-taleweaver-host>/mcp`. If you deploy behind another reverse proxy, forward `Authorization` headers and avoid response buffering on `/mcp`.

If your Docker or LAN deployment uses a self-signed TLS certificate that your MCP client does not trust, select **Self-signed HTTPS (mcp-remote)** in **Admin → System → MCP Server → Client configuration snippet** to copy a stdio bridge configuration (`npx -y mcp-remote` with `NODE_TLS_REJECT_UNAUTHORIZED=0`).

---

## Authentication

### Accepted MCP bearer credentials

The `/mcp` endpoint accepts three bearer credential types in parallel:

1. **Legacy static tokens** (`tw_mcp_...`) created in **Admin → System → MCP Server → Access tokens**. These remain supported for existing clients and are stored only as SHA-256 hashes.
2. **Internal OAuth 2.1 access tokens** issued by TaleWeaver's built-in authorization server. These are signed RS256 JWTs with a `kid` published at `/oauth/jwks`; revocation, scope, and resource binding are checked in the database on every request.
3. **External OAuth/OIDC JWTs** from a configured issuer (for example Keycloak). TaleWeaver discovers issuer metadata, validates the signature against the provider JWKS, and verifies issuer and audience before granting scopes. External MCP OAuth requires an audience and only auto-provisions a passwordless local user when explicitly enabled. Set **External client ID** to require the token's `azp`/`client_id` to match one specific client; without it, every client of that issuer that can mint the configured audience is accepted.

With MCP OAuth enabled, the response to an unauthenticated request includes `WWW-Authenticate: Bearer resource_metadata=".../.well-known/oauth-protected-resource"`, so MCP clients can discover authorization metadata automatically. That document is published whenever internal or external OAuth is enabled and lists every usable authorization server: the built-in one when **Enable internal OAuth for MCP** is on, and the configured external issuer (for example Keycloak) for external-only setups — the external issuer is only advertised once both **External issuer URL** and **External audience** are set, because that is when `/mcp` actually accepts its tokens. It is hidden with `404` when neither is enabled, which also keeps the built-in authorization-server endpoints (`/oauth/*`, `/.well-known/oauth-authorization-server`) disabled unless internal OAuth is on. When neither is enabled, only static `tw_mcp_...` tokens work and a `401` carries a bare `WWW-Authenticate: Bearer` (with `error="invalid_token"` for a rejected token) without `resource_metadata` or `resource`, so clients such as `mcp-remote` do not start an OAuth discovery that can only fail; read the JSON `detail` of the response for the reason (unknown token, revoked or expired, acting user missing or deactivated).

### Internal OAuth clients

Authorization metadata is published at `/.well-known/oauth-authorization-server` (and `/.well-known/openid-configuration`). The authorization code flow requires PKCE S256 and RFC 8707 resource binding to the canonical `/mcp` resource.

Clients can be pre-registered in the database as static/confidential clients, or registered dynamically at `POST /oauth/register` when **Allow dynamic client registration** is enabled in **Admin → System → Authentication**. Dynamic registration accepts `application_type: "web"` or `"native"` and returns the client credentials once. Native and mobile clients may use a private-use redirect scheme, including a reverse-DNS name such as `io.github.jschm42.taleweaver:/oauth/callback`, as well as `https://` redirect URIs. Alternatively, a client may use a public HTTPS **Client ID Metadata Document** whose URL is the `client_id` and which declares `client_id` and `redirect_uris`.

The authorization endpoint validates the client, redirect URI, PKCE, and scopes, then redirects the browser to the SPA consent page. A plain browser navigation never carries the app Bearer token, so the pending request is created unbound; the authenticated consent page binds it to the current user through `/api/oauth/authorize/pending/{id}`. The page shows the client name, redirect host, and requested scopes, and the decision endpoint (`/api/oauth/authorize/decision`) requires the server-side pending-request ID plus an anti-CSRF token bound to that request. The authorization response includes RFC 9207 `iss`. Access tokens and ID tokens are signed with the server's persistent RSA key; `/oauth/jwks` lists the active public keys so clients or resource servers can verify them without sharing secrets.

### External OIDC login for TaleWeaver users

Configure **Admin → System → Authentication → OIDC login** with the issuer URL, client ID, and confidential client secret. TaleWeaver auto-discovers the provider metadata, uses authorization code + PKCE S256, verifies the ID token against the provider JWKS, and links the external `iss`/`sub` pair to a local user. Unlinked identities create a passwordless user conservatively; OAuth-created users never receive a PBKDF2 password hash.

The browser OIDC callback does **not** place the app JWT in the URL fragment. Instead it redirects to a same-origin path with a short-lived one-time `oidc_code`; the frontend exchanges that code via `POST /api/auth/oidc/exchange` for the session token. The exchange code is bound to the browser that started the login through an HttpOnly `SameSite=Lax` cookie and is single-use. Post-login redirect targets are restricted to same-origin relative paths; control characters, backslashes, and encoded separators are rejected so a crafted `redirect` cannot send the code to another host.

Accounts provisioned on first SSO login are created **inactive**, so they join the same administrator approval queue as self-registered accounts. Enable **Auto-approve new SSO users** only when the identity provider already restricts access to the people who should use the server. Deactivated accounts lose MCP access immediately, including refresh-token rotation and `/oauth/userinfo`.

Set **Disable password login** to turn off every password-based entry point: the login form, `POST /api/auth/token`, self-registration, recovery-code resets, and admin-issued reset links. The setting is refused unless at least one active admin already has a linked SSO identity, so the server cannot lock itself out; remove or re-point that link in the database if the IdP becomes unusable. Existing sessions and external OIDC login continue to work.

If you run behind a TLS-terminating reverse proxy, set `PUBLIC_BASE_URL` so OAuth/OIDC metadata, issuer, resource, bearer challenges, and redirect URLs use the externally visible origin. Without it the app advertises the internal address and rejects its own access tokens.

---

## Feature Groups, Safety Toggles & Token Scoping

Every tool, resource, and prompt belongs to one of seven feature groups. Disabled groups are omitted from discovery (`tools/list`, `resources/list`, `prompts/list`) and rejected if called directly.

| Feature key | Admin UI label | Default | Notes |
|---|---|---|---|
| `read_adventures` | Library & adventure read | On | Read-only inspection of DB templates, catalogs, change-set schemas, and live docs. |
| `read_sessions` | Session inspection | On | Read-only inspection of sessions, state, player view, checkpoints, and chat history. |
| `edit_adventures` | Adventure editing & import | Off | Blueprint/adventure validation, change sets, manifest import, cutscenes, and planned audio tracks. |
| `generate_adventures` | Adventure & region generation | Off | **Consumes LLM quota.** Story suggestions, World-Builder, Region Builder, and AI validation/fixes. |
| `generate_media` | Visuals & audio rendering | Off | **Consumes Media quota.** Server-side `MediaEngine` images, uploads, audio rendering, and thumbnails. |
| `play_adventures` | Gameplay & playtesting | Off | **Consumes LLM quota.** Start sessions, play turns, answer choice dialogs, and step the Play-Agent. |
| `diagnostics` | System diagnostics & telemetry | On | SQLite/storage stats, LLM pipeline latency percentiles, and temporary playtest setting overrides. |

### Safety Toggles (Advanced)

Inside **Features & safety → Advanced safety options**:

- **Allow destructive deletes (`allow_destructive`, default off):** Required *in addition to* `edit_adventures` before `delete_adventure` is exposed or permitted. `delete_adventure` also requires `confirm_title` to match the exact adventure title. Deleting individual scenes or entities inside `apply_adventure_changes` stays governed by `edit_adventures`.
- **Allow cross-user inspection (`allow_cross_user_access`, default off):** When off, every token is restricted to adventures and sessions owned by its bound `user_id`. When on, tokens bound to an admin user can inspect and operate across all users' templates and sessions.

### Effective Permissions

Per-request permissions are the intersection of server settings and optional per-token scoping (`allowed_features`):

```
allowed = server.enabled
          AND feature in server.features (enabled)
          AND (token.allowed_features is null OR feature in token.allowed_features)
```

For tokens intended strictly for debugging or blueprint authoring, choose **Custom features** → **Read-only preset** when creating the token (`read_adventures`, `read_sessions`, `diagnostics`).

> [!NOTE]
> Game sessions are **read-only** over MCP unless the `play_adventures` feature toggle is explicitly enabled (off by default) on both the server and the token scope.

---

## Available MCP Surface

### Tools (36)

#### `read_adventures` — Library & Adventure Inspection
| Tool | Purpose |
|---|---|
| `list_adventures` | List adventure templates stored in the database. |
| `list_library_catalog` | Browse the catalog of one adventure library source (`source_id`, default source when empty) and local `.adv`/`.adz` files on disk. |
| `get_adventure_summary` | Compact ID index of scenes, exits (`FROM->TO`), NPCs, objects, scripts, status effects, quests, sections, and init script line count. |
| `get_adventure_details` | Full editor payload, filtered sections (including `status_effects`), or a single scene slice with neighboring routes and entities. |
| `export_adventure_manifest` | Export an adventure template as a complete `.adv` JSON manifest (Format `1.7.0`). |
| `list_change_set_operations` | Inspect supported operation names and allowed field schemas for `apply_adventure_changes`. |

#### `read_sessions` — Session State & Gameplay Inspection
| Tool | Purpose |
|---|---|
| `list_sessions` | List recent game sessions with player, active scene, and status metadata. |
| `get_session_state` | Runtime session snapshot: avatar stats, enriched `status_effects`, inventory/equipment, entity/exit overrides, `elapsed_ticks`, quests, variables, and pending expansions. |
| `get_session_chat` | Paginated User, Assistant, and System conversation turns. |
| `get_session_checkpoints` | Saved Chronicles Timeline checkpoints for a session. |
| `check_session_integrity` | Verify session avatar inventory and equipment fields against template object definitions. |

#### `edit_adventures` — Authoring, Validation & Import
| Tool | Purpose |
|---|---|
| `validate_blueprint` | Run structural/script checks (`analyze_blueprint`) on a tagged Story Idea / Markdown blueprint. |
| `validate_adventure` | Run structural validation on an existing template (`include_ai=true` also requires `generate_adventures`). |
| `apply_adventure_changes` | Execute a transactional change set (including `set_status_effect`, `delete_status_effect`, and consumable status triggers); defaults to `commit=false` (dry run) and blocks commits introducing new errors unless `allow_errors=true`. |
| `import_adventure_manifest` | Import an inline `.adv` JSON manifest or install an adventure from a library source (`library_id`, `library_source_id`) / disk catalog. |
| `manage_cutscenes` | Read or replace an adventure's cutscenes and intro/win/game-over cutscene IDs. |
| `manage_audio_tracks` | List, create, update, delete, or assign planned audio tracks (including Suno and Stable Audio prompts). |
| `delete_adventure` | Permanently delete an adventure template. Requires `edit_adventures`, `allow_destructive=true`, and exact `confirm_title`. |

#### `generate_adventures` — LLM World & Region Generation
| Tool | Purpose |
|---|---|
| `suggest_story_idea` | Generate or refine a title and Story Idea using the configured small LLM. |
| `generate_adventure` | Start asynchronous World-Builder generation from a Story Idea or tagged blueprint. |
| `get_generation_status` | Poll adventure or region generation progress, status, errors, and optional logs. |
| `cancel_generation` | Cancel an in-progress adventure generation job. |
| `generate_region` | Start asynchronous Region Builder generation for a planned world section. |
| `ai_validate_and_suggest_fixes` | Run AI logic validation on an adventure, or request reviewable fix proposals for a finding. |

#### `generate_media` — Visuals & Audio Rendering
| Tool | Purpose |
|---|---|
| `generate_visual` | Generate or regenerate a single visual (`cover`, `protagonist`, `scene`, `npc`, `object`, or `cutscene_slide`) via `MediaEngine`. |
| `generate_adventure_visuals` | Batch-generate missing or selected visual assets (asynchronous by default). |
| `get_visual_job_status` | Poll progress and per-target results of a `generate_adventure_visuals` job. |
| `upload_visual` | Upload a validated base64 PNG/JPEG/WEBP image for a cover, protagonist, scene, npc, object, or cutscene slide. |
| `render_audio_track` | Trigger server-side audio track rendering (`Google Lyria`, `Suno MCP` or `ComfyUI`). |
| `get_audio_job_status` | Poll status of a `render_audio_track` background job. |
| `regenerate_thumbnails` | Generate missing web thumbnails for one adventure or all accessible adventures. |

#### `play_adventures` — Gameplay & Playtesting
| Tool | Purpose |
|---|---|
| `start_game_session` | Start a new playable game session for an adventure template and return its `session_id` and initial player view. |
| `play_turn` | Execute one player turn or command (`/go`, `/travel`, `/unlock`, `/open`, `/take`, `/use`, `/say`, free text) and return narration, system notes, error events, world diff, and updated player view. |
| `answer_dialog_choice` | Answer an open choice dialog (`tw.dialog.choose`) by `dialog_id` and 0-based option `index`. |
| `run_play_agent_turn` | Run one step of the built-in [Play-Agent](play-agent.md) (optionally activating it and setting an instruction, personality, or dialogue level). |

`get_player_view` is read-only and lives under `read_sessions`.

#### `diagnostics` — System Health, LLM Telemetry & Playtest Overrides
| Tool | Purpose |
|---|---|
| `get_db_status` | Inspect SQLite journal mode, DB/WAL/SHM sizes, table record counts, and `data/` disk usage. |
| `get_llm_telemetry` | Compute LLM turn pipeline and request/response latency percentiles (`min`, `p50`, `p90`, `p95`, `max`, `avg`). |
| `begin_playtest_override` | Snapshot previous settings and temporarily override Auto-Speak / Auto-TTS (`auto_speak` / `auto_tts`, default `false`) for `ttl_seconds` (default `3600`, max `86400`), optionally targeting an existing `session_id`. |
| `get_playtest_override` | Return active override status, overridden targets, and `remaining_ttl_seconds` (auto-restores and clears if TTL expired). |
| `end_playtest_override` | Roll back every snapshotted setting to its exact pre-override value and remove the override record (idempotent if none active). |

### Live Resources (7 Static + 2 Templates)

Exposed when `read_adventures` (and `read_sessions` for session state) is enabled:

- `taleweaver://docs/world-builder-syntax` — Tagged blueprint key reference ([`docs/world-builder-syntax.md`](world-builder-syntax.md))
- `taleweaver://docs/blueprint-manual` — Blueprint authoring workflow ([`docs/world-builder-blueprint-manual.md`](world-builder-blueprint-manual.md))
- `taleweaver://docs/scripting-engine` — Sandboxed Python `tw.*` API guide ([`docs/scripting_engine.md`](scripting_engine.md))
- `taleweaver://docs/adventure-format` — `.adv` / `.adz` manifest spec ([`docs/specs/adventure_format.md`](specs/adventure_format.md))
- `taleweaver://catalogs/styles` — Configured server image styles catalog
- `taleweaver://catalogs/tones` — Configured server narrative tones catalog
- `taleweaver://catalogs/narrator-voices` — Configured narrator persona voices catalog
- `taleweaver://adventures/{template_id}/summary` — Live compact summary JSON for an adventure
- `taleweaver://sessions/{session_id}/state` — Live runtime state snapshot for a game session

### Workflow Prompts (4)

- `create_adventure_blueprint` (`read_adventures`) — Checklist for authoring validated Story Idea blueprints with deterministic puzzles and a planted twist.
- `edit_adventure_safely` (`read_adventures`) — Safe inspect → dry-run → validate → commit workflow.
- `craft_music_prompts` (`read_adventures`) — Generates Suno and Stable Audio soundtrack prompts preloaded with an adventure's tone, chapters, cutscenes, and scenes.
- `diagnose_session` (`read_sessions`) — Structured session troubleshooting checklist preloaded with runtime state.

---

## Recommended Workflows & Security Boundaries

- **Always dry-run adventure edits first:** Call `get_adventure_summary` and `list_change_set_operations`, then run `apply_adventure_changes` with `commit=false` (the default). Inspect `new_findings` and re-run with `commit=true` only when no unintended errors are introduced. Inline script code must be supplied directly in change sets (`{"$file": ...}` disk reads are disabled over MCP).
- **Poll asynchronous jobs cleanly:** Generation calls (`generate_adventure`, `generate_region`, `generate_adventure_visuals`, `render_audio_track`) return immediately with IDs (`template_id`/`session_id` or `job_id`). Poll `get_generation_status`, `get_visual_job_status`, or `get_audio_job_status` until completion.
- **Server-side settings & audit logging:** Every tool call runs under the token's acting user with global server provider/media settings applied (`apply_global_settings`) and emits a structured `mcp.tool_call` audit log entry.
- **Automated playtest overrides (suppressing Auto-Speak / Auto-TTS cleanly):** Before a playtest run, call `begin_playtest_override` (optionally passing `ttl_seconds` and/or an existing `session_id`, and optional `overrides` from the allowlist `{"auto_speak", "auto_tts"}`). TaleWeaver persists a pre-override snapshot atomically in `data/playtest_overrides.json` and suppresses:
  1. `ServerSettings.tts_settings` (`enabled` and `auto_speak`), so `GET /api/settings` and TTS endpoints see Auto-Speak/TTS disabled server-wide without permanently editing server config;
  2. `User.game_settings["tts_preferences"]` (`enabled` and voice channels `gm`, `protagonist`, `npcs`, `system`, `readables`), so new sessions started via `session_starter` inherit disabled Auto-Speak flags;
  3. `SessionState.entity_states["__tts_auto_speak__"]` when `session_id` is supplied, suppressing Auto-Speak on an already-running session.
  Poll `get_playtest_override` to inspect status and `remaining_ttl_seconds`, and always call `end_playtest_override` in teardown (`finally`) to restore every modified field to its exact pre-override value (or rely on TTL auto-expiry on the next status/override read).
- **Explicitly excluded operations:** Host setup and maintenance utilities (`generate_keys.py`, `reset_admin.py`, `freeze_catalogs.py`, `convert_assets.py`, `bundle_skill.py`), arbitrary filesystem reads/writes, and raw SQL execution are never exposed over MCP.
