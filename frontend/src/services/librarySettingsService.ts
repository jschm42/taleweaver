import { apiFetch } from '@/services/http'

/** A source the admin shares with every player (`server:<id>`). */
export interface ServerLibrarySource {
  id?: string
  name: string
  url: string
}

/** Admin settings every library has. */
export interface SourceSettings {
  builtin_enabled: boolean
  /** `official` or `server:<id>`. */
  default_source_id: string
  sources: ServerLibrarySource[]
}

/** The source from the server configuration; not editable here. */
export interface BuiltinSource {
  id: string
  name: string
  url: string
}

export type WithBuiltin<T> = T & { builtin: BuiltinSource }

export interface SourceSettingsService<T extends SourceSettings> {
  load: () => Promise<WithBuiltin<T>>
  save: (values: T) => Promise<WithBuiltin<T>>
}

/** Admin settings for adventure library sources (`/api/settings/library`). */
export interface LibrarySettings extends SourceSettings {
  max_age_rating: number
  allow_unrated: boolean
  enforce_age_rating_everywhere: boolean
}

export type LibrarySettingsResponse = WithBuiltin<LibrarySettings>

async function readJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

function sourceSettingsService<T extends SourceSettings>(path: string): SourceSettingsService<T> {
  return {
    async load(): Promise<WithBuiltin<T>> {
      return readJson<WithBuiltin<T>>(await apiFetch(path))
    },
    async save(values: T): Promise<WithBuiltin<T>> {
      const res = await apiFetch(path, {
        method: 'PUT',
        includeJson: true,
        body: JSON.stringify(values),
      })
      return readJson<WithBuiltin<T>>(res)
    },
  }
}

/** What the test of a card source found (`POST /api/settings/card-library/test`). */
interface CardSourceTest {
  name: string
  decks: number
  card_packs: number
  skipped: number
  rating_hidden: number
}

function testText(result: CardSourceTest): string {
  const parts = [
    `${result.decks} deck${result.decks === 1 ? '' : 's'}`,
    `${result.card_packs} card pack${result.card_packs === 1 ? '' : 's'}`,
  ]
  if (result.skipped > 0) parts.push(`${result.skipped} broken and skipped`)
  if (result.rating_hidden > 0) parts.push(`${result.rating_hidden} hidden by the age rating policy`)
  return `Found${result.name ? ` "${result.name}"` : ''}: ${parts.join(', ')}.`
}

/** Admin settings for card sources (`/api/settings/card-library`). */
export const cardLibrarySettingsService = {
  ...sourceSettingsService<SourceSettings>('/settings/card-library'),
  /** Loads the index below `url` and describes it; throws when it cannot be read. */
  async test(url: string): Promise<string> {
    const res = await apiFetch('/settings/card-library/test', {
      method: 'POST',
      includeJson: true,
      body: JSON.stringify({ url }),
    })
    return testText(await readJson<CardSourceTest>(res))
  },
}

export const librarySettingsService = sourceSettingsService<LibrarySettings>('/settings/library')
