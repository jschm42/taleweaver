import { apiFetch } from '@/services/http'

/** A source the admin shares with every player (`server:<id>`). */
export interface ServerLibrarySource {
  id?: string
  name: string
  url: string
}

/** Admin settings for adventure library sources (`/api/settings/library`). */
export interface LibrarySettings {
  builtin_enabled: boolean
  /** `official` or `server:<id>`. */
  default_source_id: string
  sources: ServerLibrarySource[]
  max_age_rating: number
  allow_unrated: boolean
}

export interface LibrarySettingsResponse extends LibrarySettings {
  /** The built-in source from the server configuration; not editable here. */
  builtin: { id: string; name: string; url: string }
}

async function readJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const librarySettingsService = {
  async load(): Promise<LibrarySettingsResponse> {
    return readJson<LibrarySettingsResponse>(await apiFetch('/settings/library'))
  },

  async save(values: LibrarySettings): Promise<LibrarySettingsResponse> {
    const res = await apiFetch('/settings/library', {
      method: 'PUT',
      includeJson: true,
      body: JSON.stringify(values),
    })
    return readJson<LibrarySettingsResponse>(res)
  },
}
