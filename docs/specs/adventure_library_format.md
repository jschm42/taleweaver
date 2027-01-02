# Adventure Library Format and Sources

The adventure library dialog in the portal (*Browse Library*) lists adventures from a
**library source** and installs them. Any HTTPS server that serves the layout below is a
source: a GitHub repository, a static web host, an object store bucket, a LAN mirror. No
server-side code is needed.

Implementation: `backend/services/adventure_library/` (format: `catalog.py`, `models.py`;
sources: `sources.py`, `source_access.py`; image CSP: `index_csp.py`; install:
`installer.py`). API: `backend/api/routes/adventures/library.py`, `library_sources.py`,
admin `backend/api/routes/library_settings_api.py`, `index.html` `backend/api/routes/spa_index.py`.

## 1. Layout

A source is a **base URL**. Everything is read relative to it:

```text
<base>/library.json                  index of the source
<base>/<slug>/adventure.adv          manifest of one adventure (see adventure_format.md)
<base>/<slug>/assets/...             its media, exactly the paths an .adz would contain
```

The installer downloads every file the index lists for an entry, zips them into an `.adz`
in memory and imports that through the normal importer (zip-bomb limits, manifest
validation, conflict detection). The download of one adventure is capped by
`ADVENTURE_DOWNLOAD_MAX_BYTES`.

## 2. `library.json` (schema 1)

```json
{
  "schema": 1,
  "name": "Community adventures",
  "description": "Adventures written by the TaleWeaver community.",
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
      "files": ["adventure.adv", "assets/cover.jpg", "assets/scenes/clearing.jpg"]
    }
  ]
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `schema` | yes | Must be `1`. Any other value rejects the whole index. |
| `name`, `description` | no | Shown in the library dialog for this source (max. 80 / 500 characters). |
| `adventures` | yes | List of entries. A broken entry is skipped and logged; the rest stays usable. |
| `id` | yes | The adventure's `origin_id` (UUID from the manifest). Installed adventures with this `origin_id` get update badges. The first entry with an id wins. |
| `slug` | yes | Folder name below the base URL: lowercase letters, digits and single hyphens, max. 64 characters. |
| `title`, `version` | yes | Shown in the dialog; `version` is compared with the installed version for updates. |
| `teaser`, `author`, `language`, `license` | no | Shown on the card. |
| `cover` | no | Path of the cover image inside the entry (same rules as `files`). |
| `size_bytes` | no | Total download size, shown before installing. |
| `format_version` | no | Manifest format version of `adventure.adv`. When missing, the server reads it from the first 512 bytes of the file. Below `1.3.1` the entry counts as deprecated. |
| `deprecated` | no | Marks an entry as no longer up to standard; still installable, listed after the current ones. |
| `age_rating` | no | Content age rating (`0`, `6`, `12`, `16`, or `18`; omitted/`null` means unrated). Filtered against the server's `max_age_rating` and `allow_unrated` settings. |
| `content_warnings` | no | Optional list of content warning tags (`mild_humor`, `suggestive_themes`, `fantasy_violence`, `mild_horror`, `horror`, `strong_language`, `substance_use`, `graphic_violence`, `sexual_content`). |
| `banner_text` | no | Short note (max. 20 characters) shown as a ribbon across the corner of the card, e.g. `In development`. |
| `files` | yes | Every file of the entry: `adventure.adv` (required) and paths below `assets/`. No absolute paths, `..`, `.`, empty segments, backslashes or `:?#%`. |

Unknown fields are ignored, so newer indexes stay readable by older servers.

### Publishing a source

1. Export each adventure as `.adz` and unpack it into `<slug>/`.
2. Write `library.json` with one entry per folder (list every file).
3. Serve the folder over HTTPS. Redirects are not followed, so the base URL must answer
   directly.

You can automate unpacking, index generation, and validation with
`poetry run python scripts/build_library.py` (`unpack`, `build`, `check`). For a step-by-step
setup and hosting walkthrough, see [Hosting a Custom Adventure Library](../custom-adventure-library.md).

GitHub repositories can be added by their page address
(`https://github.com/<owner>/<repo>` or `.../tree/<branch>[/<folder>]`); TaleWeaver turns it
into the `raw.githubusercontent.com` base URL (branch `main` when none is given). For
`raw.githubusercontent.com` base URLs that name a branch, the server pins every read to the
branch's current commit (GitHub API), so the CDN cache never serves an old index.

## 3. Sources

Every request names a **source id**, never a URL:

| Id | Kind | Who manages it |
| --- | --- | --- |
| `official` | built-in | Server configuration `ADVENTURE_LIBRARY_URL` (default: the `jschm42/taleweaver-adventures` repository). |
| `server:<id>` | server | The admin, under *Admin → Catalogs → Adventure sources* (`ServerSettings.library_settings`, max. 20). Visible to every player, read-only for them. |

Players cannot add sources of their own; they pick one of these in the dialog's *Source*
combo box (shown when there is more than one).

The admin also

- picks the **default source** (the built-in one or a server source) that the dialog opens
  first; a player's last pick is remembered per browser,
- can hide the built-in source (`builtin_enabled: false`),
- sets the **content rating policy** (`max_age_rating`: `0`, `6`, `12` default, `16`, or `18`;
  `allow_unrated`: `false` default). Entries above the limit or unrated when disallowed are
  hidden from the catalog/updates and rejected on library install, manual import, and MCP
  import (verified against the downloaded `adventure.adv` manifest as well).

Each source has its own cache: memory for `ADVENTURE_LIBRARY_TTL` seconds, then the network,
then the last good copy on disk (`DATA_DIR/adventure_library/library_cache*.json`), so a
source that is offline still shows its last catalog. Update badges and *Update all* consider
every source; when an adventure is listed in several, the highest version wins.

### Default adventure

The package contains no adventures. After a user's first sign-in the client calls
`POST /api/adventures/import-defaults`, which installs the default adventure (*The Architect*,
`DEFAULT_ADVENTURES` in `backend/services/default_adventures.py`) from the built-in source. Without
a connection, or when the admin switched that source off, it answers `unavailable` and the next
visit tries again; until then the setup assistant offers the library instead. **Restore Defaults**
in the portal downloads it again. Removing or renaming its `origin_id` in the official library
breaks this.

## 4. Security

- Source URLs must use `https` and carry no credentials, query or fragment.
- Only the server configuration and admins set source URLs; clients only name source ids, so
  no request can make the server fetch a URL of its choice (CWE-918). Sources may therefore
  point to internal hosts (a LAN mirror).
- `library.json` is capped at 2 MiB; every listed path is checked before it becomes a URL
  or a zip member name (CWE-22).
- Covers load in the player's browser straight from the source. The `img-src` of the
  portal's Content Security Policy (meta tag in `frontend/index.html`) therefore gets the
  origin (`https://host[:port]`) of every available source: the backend adds them whenever
  it serves `index.html` (`Cache-Control: no-cache`, so a new source counts from the next
  page load), and the Vite dev server asks `GET /library/image-origins` for them
  (`frontend/vite-plugins/libraryCoverCsp.ts`). IPv6 literal hosts are left out, so their
  covers do not load. A hidden built-in source is left out too.

## 5. API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/adventures/library/sources` | Available sources (`id`, `name`, `url`, `kind`) and `default_source_id`. |
| `GET /api/adventures/library/image-origins` | `{"origins": [...]}` for the image CSP; no sign-in needed (the dev server reads it). |
| `GET /api/adventures/library/catalog?source=<id>` | Entries of one source with the player's install state, plus `source_id`, `library_name`, `library_description`, `stale`, `rating_hidden_count` (entries the age rating policy left out; the browser shows a notice when it is above 0) and `max_age_rating`. Empty `source` = default source. |
| `POST /api/adventures/library/refresh?source=<id>` | Same, bypassing the cache. |
| `POST /api/adventures/library/install` | `{"id": "<entry id>", "source": "<source id>"}`. |
| `GET /api/adventures/library/updates` | Installed adventures with a newer version in any source (`source_id` per update). |
| `GET` / `PUT /api/settings/library` | Admin only: `builtin_enabled`, `default_source_id`, `sources`, `max_age_rating`, `allow_unrated`. |

MCP: `list_library_catalog` takes `source_id`, `import_adventure_manifest` takes
`library_source_id` next to `library_id` (see [mcp_server.md](mcp_server.md)).
