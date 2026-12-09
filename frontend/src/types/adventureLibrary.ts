/**
 * Adventure library API contract.
 * Mirrors backend/services/adventure_library/models.py and
 * backend/api/routes/adventures/library.py.
 */

/** One adventure as listed in the repository's `library.json` (`LibraryEntry`). */
export interface AdventureCatalogEntry {
  id: string
  slug: string
  title: string
  teaser: string
  version: string
  author: string
  language: string
  license: string
  cover: string | null
  size_bytes: number
  /** No longer up to the current standard; still installable, hidden unless the user opts in. */
  deprecated: boolean
  /** Manifest format version of adventure.adv (from the index or the file header); null if unknown. */
  format_version?: string | null
  files: string[]
}

/** A library entry merged with the caller's install state (`LibraryItemView`). */
export interface AdventureLibraryItem {
  entry: AdventureCatalogEntry
  cover_url: string | null
  installed_version: string | null
  update_available: boolean
}

/** Response of `GET /library/catalog` and `POST /library/refresh`. */
export interface AdventureCatalogResponse {
  items: AdventureLibraryItem[]
  stale: boolean
  /** The source that answered (the default source when none was asked for). */
  source_id: string
  /** Optional `name` / `description` of the source's `library.json`. */
  library_name: string
  library_description: string
}

/**
 * Where a catalog comes from: `official` (built in), `server:<id>` (set by the admin) or
 * `user:<id>` (the player's own; the only kind the player may edit).
 * Mirrors backend/services/adventure_library/sources.py.
 */
export type LibrarySourceKind = 'builtin' | 'server' | 'user'

export interface LibrarySource {
  id: string
  name: string
  url: string
  kind: LibrarySourceKind
  editable: boolean
}

/** Response of `GET` / `PUT /library/sources`. */
export interface LibrarySourcesResponse {
  sources: LibrarySource[]
  default_source_id: string | null
  allow_user_sources: boolean
}

/** One own source as sent to `PUT /library/sources`; the id is the part after `user:`. */
export interface OwnLibrarySourceInput {
  id?: string
  name: string
  url: string
}

/** An installed adventure with a newer library version (`GET /library/updates`). */
export interface AdventureLibraryUpdate {
  template_id: string
  library_id: string
  version: string
  source_id: string
}

/** Response of `GET /library/updates`; empty when the repository is unreachable. */
export interface AdventureLibraryUpdatesResponse {
  updates: AdventureLibraryUpdate[]
  stale: boolean
}

/** Response of `POST /library/install`. */
export interface AdventureInstallResponse {
  template_id: string | null
  version: string
}
