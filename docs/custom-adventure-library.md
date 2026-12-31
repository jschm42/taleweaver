# Hosting a Custom Adventure Library

You can host your own TaleWeaver adventure catalog (`library.json` plus unpacked adventure folders) on a public GitHub repository, static web server, object store, or internal HTTPS mirror. TaleWeaver fetches `library.json` directly over HTTPS and downloads listed files on demand — no backend code is required on the library host.

Talewyrd cards and decks have their own index and sources; see [Card Library](specs/card_library.md#3-repositories).

For the full wire specification and API details, see [Adventure Library Format and Sources](specs/adventure_library_format.md).

---

## 1. Requirements & Limits

* **HTTPS only:** Source URLs must start with `https://` and must not include credentials (`user:pass@`), query strings, or fragments.
* **No redirects:** HTTP `301` / `302` redirects are not followed. Every URL (`<base>/library.json` and every `<base>/<slug>/<file>`) must answer directly with `200 OK`.
* **Index size limit:** `library.json` is capped at **2 MiB** (`2,097,152` bytes).
* **Adventure size limit:** Downloads per adventure are capped by `ADVENTURE_DOWNLOAD_MAX_BYTES` (default **100 MiB** / `104,857,600` bytes).
* **Safe relative paths:** Every entry in `files` (and `cover`) must be either `adventure.adv` or a plain relative path under `assets/` (no leading `/`, `.`, `..`, backslashes, or `:?#%`).

---

## 2. Directory Layout

A library source is served from a **base URL** with this structure:

```text
my-adventures/
├── library.json
├── dark-forest/
│   ├── adventure.adv
│   └── assets/
│       ├── cover.jpg
│       └── scenes/
│           └── clearing.jpg
└── sunken-citadel/
    ├── adventure.adv
    └── assets/
        └── cover.png
```

* Each `<slug>` folder name may contain only lowercase ASCII letters (`a-z`), digits (`0-9`), and single hyphens (`-`), up to 64 characters (`^[a-z0-9]+(-[a-z0-9]+)*$`).
* Keep files inside each adventure folder limited to `adventure.adv` and `assets/...`.

---

## 3. Quick Start with `scripts/build_library.py`

TaleWeaver includes `scripts/build_library.py` to unpack `.adz` exports, generate `library.json`, and validate your repository before publishing.

### Step 1: Prepare & Export Adventures as `.adz`

In the TaleWeaver Editor before exporting:

1. Fill in the adventure metadata that the library dialog displays: **Version** (e.g. `1.0.0`), **Creator**, **Language**, **License**, and **Teaser**.
2. Set **Age rating** (`0`, `6`, `12`, `16`, or `18`) and **Content warnings** if applicable. Unrated adventures are hidden by default (`allow_unrated: false`); the editor validation warns (`content_rating_missing`) when an adventure has neither.
3. Export as **`.adz`** (not raw `.adv`). An `.adz` export ensures:
   * `adventure.origin_id` is assigned (used as `id` in `library.json` for update detection),
   * media paths are localized to `assets/...`, and
   * the manifest uses the current format version (`1.6.0`).

### Step 2: Unpack `.adz` Files & Build `library.json`

Unpack one or more `.adz` archives into your library directory:

```bash
poetry run python scripts/build_library.py unpack /path/to/my-adventures \
  ~/Downloads/*.adz \
  --name "My Community Library" \
  --description "Custom adventures for our gaming group."
```

* Folder slugs are derived from each `.adz` filename (or use `--slug my-slug` when unpacking a single `.adz`).
* `library.json` is generated automatically unless `--no-index` is passed.

### Step 3: Update an Existing Adventure

1. Bump the adventure's **Version** in TaleWeaver (e.g. `1.0.0` → `1.1.0`) and re-export the `.adz`.
2. Re-unpack with `--overwrite`:

```bash
poetry run python scripts/build_library.py unpack /path/to/my-adventures \
  ~/Downloads/dark-forest-1.1.0.adz --overwrite
```

Because `origin_id` matches the existing folder's `adventure.adv`, `build_library.py` automatically reuses the existing `<slug>/` folder, removes stale assets from the previous version, and updates `library.json`.

### Step 4: Rebuild After Manual Edits

If you edit `adventure.adv` or replace an image under `assets/` directly, regenerate `library.json`:

```bash
# Preview the generated JSON without modifying library.json
poetry run python scripts/build_library.py build /path/to/my-adventures --dry-run

# Write library.json (preserves existing name, description, and manual deprecated flags)
poetry run python scripts/build_library.py build /path/to/my-adventures
```

### Step 5: Validate Before Publishing

Verify that `library.json`, every `adventure.adv` manifest, `origin_id`, `version`, `age_rating`, `size_bytes`, and every file under `assets/` are consistent:

```bash
poetry run python scripts/build_library.py check /path/to/my-adventures
poetry run python scripts/build_library.py check /path/to/my-adventures --strict
```

With `--strict`, warnings (such as unlisted files in `assets/`, unlisted folders, or mismatched `size_bytes`) also return exit code `1`.

---

## 4. Writing `library.json` Manually

If you maintain `library.json` by hand or with your own tooling, use `schema: 1`:

```json
{
  "schema": 1,
  "name": "My Community Library",
  "description": "Custom adventures for our gaming group.",
  "adventures": [
    {
      "id": "0f9a7c3e-5b1d-4c2e-9a77-2d4b1f0e8c11",
      "slug": "dark-forest",
      "title": "The Dark Forest",
      "teaser": "Something moves between the trees.",
      "version": "1.2.0",
      "author": "Jane Doe",
      "language": "en",
      "license": "CC BY-SA 4.0",
      "cover": "assets/cover.jpg",
      "size_bytes": 7340032,
      "format_version": "1.6.0",
      "deprecated": false,
      "age_rating": 12,
      "content_warnings": ["mild_horror"],
      "files": [
        "adventure.adv",
        "assets/cover.jpg",
        "assets/scenes/clearing.jpg"
      ]
    }
  ]
}
```

### Field Mapping (`adventure.adv` → `library.json`)

| `library.json` entry field | Source in `adventure.adv` | Notes |
| --- | --- | --- |
| `id` | `adventure.origin_id` | **Required.** Stable UUID used to match updates. |
| `slug` | *(folder name)* | **Required.** Lowercase letters, digits, single hyphens (`<= 64` chars). |
| `title` | `adventure.title` | **Required.** |
| `version` | `adventure.version` | **Required.** Adventure release version (e.g. `1.2.0`). |
| `teaser` | `adventure.teaser` | Optional card subtitle. |
| `author` | `adventure.creator` | Optional creator name (note the field rename). |
| `language` | `adventure.language` | Optional language code (e.g. `en`, `de`). |
| `license` | `adventure.license` | Optional license string. |
| `cover` | `adventure.image_url` | Optional relative path under `assets/` (must appear in `files`). |
| `size_bytes` | *(sum of `files` sizes)* | Optional byte count shown before download. |
| `format_version` | top-level `version` | Optional manifest schema version (e.g. `1.6.0`); below `1.3.1` counts as deprecated. |
| `age_rating` | `adventure.age_rating` | `0`, `6`, `12`, `16`, `18`, or omitted/`null` (unrated). Must match `adventure.adv`. |
| `content_warnings` | `adventure.content_warnings` | Canonical warning IDs (`mild_humor`, `suggestive_themes`, `fantasy_violence`, `mild_horror`, `horror`, `strong_language`, `substance_use`, `graphic_violence`, `sexual_content`). |
| `banner_text` | `adventure.banner_text` | Optional short note (max. 20 characters) on the corner ribbon of the card, e.g. `In development`. |
| `files` | `adventure.adv` + `assets/**` | **Required.** Every file downloaded when installing the adventure. |

See [Adventure Library Format and Sources](specs/adventure_library_format.md#2-libraryjson-schema-1) for the complete schema reference.

---

## 5. Hosting Options

### Option A: Public GitHub Repository (Recommended)

1. Push your `library.json` and `<slug>/` folders to a **public** GitHub repository (for an example layout, see [`jschm42/taleweaver-adventures`](https://github.com/jschm42/taleweaver-adventures)).
2. Use the repository web URL directly when adding the source in TaleWeaver:
   * Root of default branch (`main`): `https://github.com/<owner>/<repo>`
   * Specific branch or subfolder: `https://github.com/<owner>/<repo>/tree/<branch>` or `https://github.com/<owner>/<repo>/tree/<branch>/<folder>`
3. TaleWeaver automatically converts GitHub repository URLs into `https://raw.githubusercontent.com/...` URLs and resolves the branch's latest commit via the GitHub API so CDN caching never hides a fresh push.

> **Private GitHub repositories are not supported:** TaleWeaver rejects source URLs with embedded credentials and does not attach GitHub tokens to library fetches.

### Option B: Static HTTPS Server, Object Storage, or LAN Mirror

You can serve the exact same folder from Nginx, Caddy, S3/R2, or an internal LAN web server:

* Point TaleWeaver at the base URL that directly contains `library.json` (e.g. `https://adventures.example.com` or `https://mirror.lan:8443/taleweaver`).
* Ensure the server responds with `200 OK` without HTTP redirects (`301`/`302`).
* **TLS & CSP rules:**
  * Both the TaleWeaver backend (for fetching `library.json` and files) and player browsers (for loading cover images directly) must trust the TLS certificate.
  * TaleWeaver automatically adds each configured source's `https://host[:port]` origin to the portal's `img-src` Content Security Policy (`index.html`).
  * Use a DNS hostname or IPv4 address — IPv6 literal hosts are excluded from the CSP origin list, so cover images from IPv6 literals will not render.

---

## 6. Registering the Source in TaleWeaver

1. Sign in as an administrator and open **Admin → Catalogs → Adventure sources**.
2. Under **Server sources**, add your source name and HTTPS URL (up to **20** server sources can be configured).
3. Optionally:
   * change **Default source** so the *Browse Library* dialog opens your custom catalog first,
   * toggle **Offer TaleWeaver Adventures** off (`builtin_enabled: false`) to hide the built-in catalog, and
   * configure **Content rating policy** (**Maximum allowed age rating**, default `12`, and **Allow unrated content**, default `false`).
4. Click **Save**. Players see the shared sources in the *Browse Library* dialog's *Source* selector (read-only for non-admins).

### Server Configuration & Caching

* **Override the built-in source:** Set `ADVENTURE_LIBRARY_URL` in `.env` / environment variables if you want to replace the `official` source itself.
* **Cache TTL:** `ADVENTURE_LIBRARY_TTL` controls how many seconds `library.json` is cached in memory (default `600` seconds). Clicking **Refresh** in the *Browse Library* dialog bypasses the cache immediately.

---

## 7. Troubleshooting

* **Adventures do not appear in *Browse Library*:**
  * Check the server's **Content rating policy** (*Admin → Catalogs → Adventure sources*). By default, `max_age_rating` is `12` and `allow_unrated` is `false`, so `16+`, `18+`, or unrated entries are filtered out (a notice shows how many entries were hidden).
  * If `format_version` is below `1.3.1` or `deprecated: true` is set, the entry is hidden unless **Show deprecated** is enabled in the dialog.
* **Cover images appear broken:**
  * Reload the browser tab once after adding a new source so the updated `img-src` CSP header in `index.html` takes effect.
  * Confirm the cover path in `library.json` exists under `<slug>/assets/...`, uses HTTPS with a browser-trusted certificate, and is not served from an IPv6 literal host.
* **Updates do not trigger an update badge:**
  * `id` in `library.json` must match `adventure.origin_id` of the installed adventure, and `version` must be strictly higher than the installed version (e.g. `1.1.0` > `1.0.0`).
* **Install fails with a manifest or rating error:**
  * TaleWeaver verifies `adventure.adv` on download as well as `library.json`. Run `poetry run python scripts/build_library.py check <dir> --strict` to catch mismatches before pushing.
