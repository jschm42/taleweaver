# Adventure Library Format and Sources

The adventure library dialog in the portal (*Browse Library*) lists adventures from a
**library source** and installs them. Any HTTPS server that serves the layout below is a
source: a GitHub repository, a static web host, an object store bucket, a LAN mirror. No
server-side code is needed.

Implementation: `backend/services/adventure_library/` (format: `catalog.py`, `models.py`;
sources: `sources.py`, `source_access.py`; SSRF guard: `url_guard.py`; install:
`installer.py`). API: `backend/api/routes/adventures/library.py`,
`library_sources.py`, `library_cover.py`, admin `backend/api/routes/library_settings_api.py`.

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
| `files` | yes | Every file of the entry: `adventure.adv` (required) and paths below `assets/`. No absolute paths, `..`, `.`, empty segments, backslashes or `:?#%`. |

Unknown fields are ignored, so newer indexes stay readable by older servers.

### Publishing a source

1. Export each adventure as `.adz` and unpack it into `<slug>/`.
2. Write `library.json` with one entry per folder (list every file).
3. Serve the folder over HTTPS. Redirects are not followed, so the base URL must answer
   directly.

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
| `server:<id>` | server | The admin, under *Admin → Catalogs → Adventure sources* (`ServerSettings.library_settings`). Visible to every player, read-only for them. |
| `user:<id>` | user | Each player for themself, via *Manage sources* in the library dialog (`User.game_settings["library_sources"]`, max. 10). |

The admin also

- picks the **default source** (the built-in one or a server source) that the dialog opens
  first; a player's last pick is remembered per browser,
- can hide the built-in source (`builtin_enabled: false`),
- can switch players' own sources off (`allow_user_sources: false`); stored player sources
  are then hidden and `PUT /library/sources` answers 403.

Each source has its own cache: memory for `ADVENTURE_LIBRARY_TTL` seconds, then the network,
then the last good copy on disk (`DATA_DIR/adventure_library/library_cache*.json`), so a
source that is offline still shows its last catalog. Update badges and *Update all* consider
every source of the player; when an adventure is listed in several, the highest version wins.

## 4. Security

- Source URLs must use `https` and carry no credentials, query or fragment.
- Player sources may not name local or private hosts, and the server fetches them through a
  transport that resolves every host and refuses loopback, private, link-local, carrier-grade
  NAT and reserved addresses (CWE-918). A DNS-rebinding host with a very short TTL could
  still slip between check and connect; admins who need a hard guarantee switch player
  sources off.
- Admin sources are trusted and may point to internal hosts (a LAN mirror).
- `library.json` is capped at 2 MiB; every listed path is checked before it becomes a URL
  or a zip member name (CWE-22).
- The portal's Content Security Policy only allows images from TaleWeaver itself and
  `raw.githubusercontent.com`. Covers of other sources are fetched by the server
  (`GET /library/cover`, max. 5 MiB, JPEG / PNG / WebP / GIF / AVIF only, never SVG) under
  the same rules as above, so players' browsers never contact a source directly.

## 5. API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/adventures/library/sources` | Sources of the player (`id`, `name`, `url`, `kind`, `editable`), `default_source_id`, `allow_user_sources`. |
| `PUT /api/adventures/library/sources` | Replace the player's own sources: `{"sources": [{"id"?, "name", "url"}]}`. |
| `GET /api/adventures/library/catalog?source=<id>` | Entries of one source with the player's install state, plus `source_id`, `library_name`, `library_description`, `stale`. Empty `source` = default source. |
| `POST /api/adventures/library/refresh?source=<id>` | Same, bypassing the cache. |
| `GET /api/adventures/library/cover?source=<id>&id=<entry id>` | Cover image of an entry, fetched by the server; the catalog's `cover_url` points here for sources outside the CSP. |
| `POST /api/adventures/library/install` | `{"id": "<entry id>", "source": "<source id>"}`. |
| `GET /api/adventures/library/updates` | Installed adventures with a newer version in any of the player's sources (`source_id` per update). |
| `GET` / `PUT /api/settings/library` | Admin only: `builtin_enabled`, `default_source_id`, `allow_user_sources`, `sources`. |

MCP: `list_library_catalog` takes `source_id`, `import_adventure_manifest` takes
`library_source_id` next to `library_id` (see [mcp_server.md](mcp_server.md)).
